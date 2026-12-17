from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.ingestion import IngestedFile
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.store import ScoredChunk, VectorStore, get_vector_store

UNKNOWN_DOCUMENT_TITLE = "Untitled document"
UNKNOWN_FILE_TITLE = "Untitled file"


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: ScoredChunk
    source_title: str

    @property
    def source_type(self) -> str:
        return self.chunk.source.kind


def _titles(
    db: Session,
    *,
    document_ids: set[uuid.UUID],
    file_ids: set[uuid.UUID],
) -> tuple[dict, dict]:
    documents = dict(
        db.execute(
            select(Document.id, Document.title).where(Document.id.in_(document_ids))
        ).all()
    ) if document_ids else {}
    files = dict(
        db.execute(
            select(IngestedFile.id, IngestedFile.original_filename)
            .where(IngestedFile.id.in_(file_ids))
        ).all()
    ) if file_ids else {}
    return documents, files


def retrieve(
    db: Session,
    *,
    project_id: uuid.UUID,
    readable_document_ids: Sequence[uuid.UUID],
    readable_ingested_file_ids: Sequence[uuid.UUID],
    query: str,
    k: int | None = None,
    embedding_service: EmbeddingService | None = None,
    store: VectorStore | None = None,
) -> list[RetrievedChunk]:
    embedding_service = embedding_service or EmbeddingService()
    store = store or get_vector_store()
    k = k or settings.RAG_TOP_K

    documents = list(readable_document_ids)
    files = list(readable_ingested_file_ids)
    if (not documents and not files) or not query.strip():
        return []

    query_vector = embedding_service.embed_one(query)
    scored = store.search(
        db,
        project_id=project_id,
        readable_document_ids=documents,
        readable_ingested_file_ids=files,
        query_embedding=query_vector,
        k=k,
    )
    if not scored:
        return []

    document_titles, file_titles = _titles(
        db,
        document_ids={c.document_id for c in scored if c.document_id},
        file_ids={c.ingested_file_id for c in scored if c.ingested_file_id},
    )

    retrieved: list[RetrievedChunk] = []
    for chunk in scored:
        if chunk.document_id is not None:
            title = document_titles.get(chunk.document_id, UNKNOWN_DOCUMENT_TITLE)
        else:
            title = file_titles.get(chunk.ingested_file_id, UNKNOWN_FILE_TITLE)
        retrieved.append(RetrievedChunk(chunk=chunk, source_title=title))
    return retrieved
