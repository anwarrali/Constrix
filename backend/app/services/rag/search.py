from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Sequence

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.ingestion import IngestedFile
from app.services.rag.embeddings import EmbeddingError, EmbeddingService
from app.services.rag.store import get_vector_store

logger = logging.getLogger(__name__)

SEMANTIC_K = 40
KEYWORD_ROW_LIMIT = 300
MAX_RESULTS = 25
MAX_SNIPPETS = 3
SNIPPET_CHARS = 240
MIN_SEMANTIC_SCORE = 0.25

_TERM = re.compile(r"[\w؀-ۿ][\w؀-ۿ.\-/]*", re.UNICODE)
_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "what", "which", "where",
    "are", "was", "has", "have", "any", "all", "file", "files", "document",
    "documents", "about", "mention", "mentions", "find", "show",
    "في", "من", "على", "عن", "ما", "هل", "التي", "الذي", "اللي", "وين", "شو",
    "ملف", "ملفات", "مستند", "مستندات",
}


def query_terms(query: str) -> list[str]:
    seen: dict[str, None] = {}
    for raw in _TERM.findall(query.lower()):
        term = raw.strip(".-/")
        if len(term) < 2 or term in _STOP:
            continue
        seen.setdefault(term, None)
    return sorted(seen, key=len, reverse=True)[:8]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _snippet(content: str, terms: Sequence[str]) -> str:
    text = " ".join(content.split())
    lower = text.lower()
    hit = next((lower.find(t) for t in terms if t in lower), -1)
    if hit < 0 or len(text) <= SNIPPET_CHARS:
        return text[:SNIPPET_CHARS] + ("…" if len(text) > SNIPPET_CHARS else "")
    start = max(0, hit - SNIPPET_CHARS // 3)
    end = min(len(text), start + SNIPPET_CHARS)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


@dataclass
class SearchSnippet:
    page: int
    snippet: str
    score: float


@dataclass
class SearchHit:
    source_type: str
    source_id: uuid.UUID
    title: str
    format: str | None = None
    document_type: str | None = None
    score: float = 0.0
    matched_terms: set[str] = field(default_factory=set)
    title_match: bool = False
    semantic: bool = False
    snippets: list[SearchSnippet] = field(default_factory=list)


@dataclass
class SearchOutcome:
    hits: list[SearchHit]
    semantic_used: bool


def _key(document_id, file_id) -> tuple[str, uuid.UUID]:
    return ("DOCUMENT", document_id) if document_id else ("INGESTED_FILE", file_id)


def search_project_files(
    db: Session,
    *,
    project_id: uuid.UUID,
    readable_document_ids: Sequence[uuid.UUID],
    readable_ingested_file_ids: Sequence[uuid.UUID],
    query: str,
    embedding_service: EmbeddingService | None = None,
) -> SearchOutcome:
    documents = list(readable_document_ids)
    files = list(readable_ingested_file_ids)
    terms = query_terms(query)
    if (not documents and not files) or not query.strip():
        return SearchOutcome(hits=[], semantic_used=False)

    hits: dict[tuple[str, uuid.UUID], SearchHit] = {}
    chunk_rows: dict[tuple[str, uuid.UUID], list[tuple[int, str, float, set[str]]]] = {}

    def add_chunk(document_id, file_id, page, content, score, matched):
        chunk_rows.setdefault(_key(document_id, file_id), []).append(
            (page or 1, content, score, matched)
        )

    source_filters = []
    if documents:
        source_filters.append(DocumentChunk.document_id.in_(documents))
    if files:
        source_filters.append(DocumentChunk.ingested_file_id.in_(files))

    semantic_used = False
    try:
        vector = (embedding_service or EmbeddingService()).embed_one(query)
        scored = get_vector_store().search(
            db,
            project_id=project_id,
            readable_document_ids=documents,
            readable_ingested_file_ids=files,
            query_embedding=vector,
            k=SEMANTIC_K,
        )
        semantic_used = True
        for chunk in scored:
            if chunk.score < MIN_SEMANTIC_SCORE:
                continue
            lower = chunk.content.lower()
            add_chunk(chunk.document_id, chunk.ingested_file_id, chunk.page_number,
                      chunk.content, chunk.score, {t for t in terms if t in lower})
    except EmbeddingError as error:
        logger.warning("file search falling back to keyword only: %s", error)
    except Exception:  # noqa: BLE001 — search must not 500 on the vector arm
        logger.exception("semantic arm of file search failed; keyword only")
        db.rollback()

    if terms:
        rows = db.execute(
            select(
                DocumentChunk.document_id,
                DocumentChunk.ingested_file_id,
                DocumentChunk.page_number,
                DocumentChunk.content,
            )
            .where(
                DocumentChunk.project_id == project_id,
                or_(*source_filters),
                or_(*[DocumentChunk.content.ilike(f"%{_escape_like(t)}%", escape="\\") for t in terms]),
            )
            .limit(KEYWORD_ROW_LIMIT)
        ).all()
        for row in rows:
            lower = row.content.lower()
            matched = {t for t in terms if t in lower}
            add_chunk(row.document_id, row.ingested_file_id, row.page_number,
                      row.content, 0.0, matched)

    doc_meta = {}
    if documents:
        title_filter = (
            or_(*[Document.title.ilike(f"%{_escape_like(t)}%", escape="\\") for t in terms])
            if terms else None
        )
        ids_needed = {k[1] for k in chunk_rows if k[0] == "DOCUMENT"}
        conditions = [Document.id.in_(ids_needed)] if ids_needed else []
        if title_filter is not None:
            conditions.append(title_filter)
        if conditions:
            for row in db.execute(
                select(Document.id, Document.title, Document.detected_format, Document.document_type)
                .where(Document.id.in_(documents), Document.project_id == project_id, or_(*conditions))
            ).all():
                doc_meta[row.id] = row
    file_meta = {}
    if files:
        name_filter = (
            or_(*[IngestedFile.original_filename.ilike(f"%{_escape_like(t)}%", escape="\\") for t in terms])
            if terms else None
        )
        ids_needed = {k[1] for k in chunk_rows if k[0] == "INGESTED_FILE"}
        conditions = [IngestedFile.id.in_(ids_needed)] if ids_needed else []
        if name_filter is not None:
            conditions.append(name_filter)
        if conditions:
            for row in db.execute(
                select(IngestedFile.id, IngestedFile.original_filename, IngestedFile.detected_format)
                .where(IngestedFile.id.in_(files), IngestedFile.project_id == project_id, or_(*conditions))
            ).all():
                file_meta[row.id] = row

    for doc_id, row in doc_meta.items():
        title_lower = (row.title or "").lower()
        hit = hits.setdefault(("DOCUMENT", doc_id), SearchHit(
            source_type="DOCUMENT", source_id=doc_id, title=row.title or "Untitled document",
            format=row.detected_format,
            document_type=getattr(row.document_type, "value", row.document_type),
        ))
        title_terms = {t for t in terms if t in title_lower}
        if title_terms:
            hit.title_match = True
            hit.matched_terms |= title_terms
    for file_id, row in file_meta.items():
        name_lower = (row.original_filename or "").lower()
        hit = hits.setdefault(("INGESTED_FILE", file_id), SearchHit(
            source_type="INGESTED_FILE", source_id=file_id,
            title=row.original_filename or "Untitled file", format=row.detected_format,
        ))
        name_terms = {t for t in terms if t in name_lower}
        if name_terms:
            hit.title_match = True
            hit.matched_terms |= name_terms

    for key, chunks in chunk_rows.items():
        hit = hits.get(key)
        if hit is None:
            continue
        best_semantic = max((c[2] for c in chunks), default=0.0)
        hit.semantic = best_semantic > 0
        for _, _, _, matched in chunks:
            hit.matched_terms |= matched
        seen_pages: set[int] = set()
        ranked = sorted(chunks, key=lambda c: (len(c[3]), c[2]), reverse=True)
        for page, content, score, matched in ranked:
            if page in seen_pages:
                continue
            seen_pages.add(page)
            hit.snippets.append(SearchSnippet(page=page, snippet=_snippet(content, terms), score=score))
            if len(hit.snippets) >= MAX_SNIPPETS:
                break
        hit.score = best_semantic

    for hit in hits.values():
        coverage = len(hit.matched_terms) / len(terms) if terms else 0.0
        hit.score = round(hit.score + 0.6 * coverage + (0.3 if hit.title_match else 0.0), 4)

    ordered = sorted(hits.values(), key=lambda h: h.score, reverse=True)
    return SearchOutcome(hits=[h for h in ordered if h.score > 0][:MAX_RESULTS], semantic_used=semantic_used)
