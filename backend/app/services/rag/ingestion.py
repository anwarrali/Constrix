from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_governance import AIProviderCall
from app.db.database import SessionLocal
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.ingestion import IngestedFile
from app.services.jobs import enqueue
from app.services.private_storage import private_storage
from app.services.rag import pdf_text, text_source
from app.services.rag.chunking import chunk_pages
from app.services.rag.embeddings import EmbeddingError, EmbeddingService
from app.services.rag.pdf_text import DocumentTextError, PageText
from app.services.rag.store import (
    ChunkSource, PreparedChunk, VectorStore, get_vector_store,
)

logger = logging.getLogger("uvicorn.error").getChild("rag.ingestion")

STATUS_NOT_INDEXED = "NOT_INDEXED"
STATUS_INDEXING = "INDEXING"
STATUS_READY = "READY"
STATUS_FAILED = "FAILED"


class IndexingInProgress(Exception):
    pass


class IndexingSuperseded(IndexingInProgress):
    pass


class IndexingFailed(Exception):
    pass


class NotIndexable(Exception):
    pass


@dataclass(frozen=True)
class IndexResult:
    document_id: uuid.UUID
    status: str
    page_count: int
    chunk_count: int
    indexed_at: datetime | None
    source: str = "DOCUMENT"


@dataclass(frozen=True)
class _Target:
    model: type
    id: uuid.UUID
    project_id: uuid.UUID
    source: ChunkSource
    tracks_page_count: bool
    claimed_at: datetime | None = None

    @classmethod
    def for_document(cls, document: Document) -> "_Target":
        return cls(
            model=Document, id=document.id, project_id=document.project_id,
            source=ChunkSource.from_document(document.id), tracks_page_count=True,
        )

    @classmethod
    def for_ingested_file(cls, file: IngestedFile) -> "_Target":
        return cls(
            model=IngestedFile, id=file.id, project_id=file.project_id,
            source=ChunkSource.from_ingested_file(file.id), tracks_page_count=False,
        )

    @property
    def label(self) -> str:
        return "document" if self.model is Document else "file"


def _claim(db: Session, target: _Target, *, force: bool) -> datetime:
    model = target.model
    statement = update(model).where(model.id == target.id)
    if not force:
        statement = statement.where(model.index_status != STATUS_INDEXING)

    started_at = datetime.now(timezone.utc)
    result = db.execute(
        statement.values(
            index_status=STATUS_INDEXING,
            index_error=None,
            indexed_at=None,
            index_started_at=started_at,
        )
    )
    if not result.rowcount:
        db.rollback()
        raise IndexingInProgress(
            f"This {target.label} is already being indexed. If a previous run "
            "was interrupted, retry with force=true."
        )
    db.commit()
    return started_at


def _assert_source_owned(db: Session, target: _Target) -> None:
    row = db.execute(select(target.model.id).where(
        target.model.id == target.id, target.model.index_status == STATUS_INDEXING,
        target.model.index_started_at == target.claimed_at,
    ).with_for_update()).first()
    if row is None:
        raise IndexingSuperseded("A newer indexing attempt owns this source")


def _fail(db: Session, target: _Target, reason: str) -> None:
    db.rollback()
    _assert_source_owned(db, target)
    db.execute(delete_chunks_statement(target.source))
    values = {
        "index_status": STATUS_FAILED,
        "index_error": reason[:500],
        "indexed_at": None,
        "index_started_at": None,
    }
    if target.tracks_page_count:
        values["page_count"] = None
    db.execute(update(target.model).where(target.model.id == target.id).values(**values))
    db.commit()


def delete_chunks_statement(source: ChunkSource):
    from sqlalchemy import delete

    return delete(DocumentChunk).where(source.column == source.id)


def _record_provider_call(
    db: Session,
    *,
    project_id: uuid.UUID,
    reason: str,
    model: str,
    latency_ms: int,
    success: bool,
    tokens: int | None = None,
    error_code: str | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(
        AIProviderCall(
            project_id=project_id,
            correlation_id=f"rag:{uuid.uuid4().hex[:16]}",
            reason=reason,
            provider="openai",
            model=model,
            latency_ms=latency_ms,
            success="success" if success else "failure",
            input_tokens=tokens,
            error_code=error_code,
            metadata_json=metadata or {},
        )
    )


def index_document(
    db: Session,
    document: Document,
    *,
    embedding_service: EmbeddingService | None = None,
    store: VectorStore | None = None,
    force: bool = False,
) -> IndexResult:
    target = _Target.for_document(document)
    storage_key = document.storage_key
    file_url = document.file_url

    def read_pages() -> list[PageText]:
        if storage_key:
            with private_storage.local_path(storage_key) as path:
                if document.detected_format == "XLSX":
                    from app.services.rag.xlsx_text import extract_pages as extract_xlsx_pages

                    return extract_xlsx_pages(path)
                pdf_text.assert_indexable(path)
                return pdf_text.extract_pages(path)
        path = pdf_text.resolve_upload_path(file_url)
        pdf_text.assert_indexable(path)
        return pdf_text.extract_pages(path)

    return _run(
        db, target, read_pages,
        embedding_service=embedding_service, store=store, force=force,
    )


def index_ingested_file(
    db: Session,
    file: IngestedFile,
    *,
    embedding_service: EmbeddingService | None = None,
    store: VectorStore | None = None,
    force: bool = False,
) -> IndexResult:
    if not text_source.is_indexable(file):
        raise NotIndexable(text_source.why_not_indexable(file))

    target = _Target.for_ingested_file(file)
    file_id = file.id

    def read_pages() -> list[PageText]:
        current = db.get(IngestedFile, file_id)
        if current is None:
            raise DocumentTextError("The file no longer exists")
        return text_source.pages_for(db, current)

    return _run(
        db, target, read_pages,
        embedding_service=embedding_service, store=store, force=force,
    )


def _run(
    db: Session,
    target: _Target,
    read_pages,
    *,
    embedding_service: EmbeddingService | None,
    store: VectorStore | None,
    force: bool,
) -> IndexResult:
    embedding_service = embedding_service or EmbeddingService()
    store = store or get_vector_store()
    project_id = target.project_id

    target = replace(target, claimed_at=_claim(db, target, force=force))

    try:
        pages = read_pages()
        chunks = chunk_pages(pages)
        if not chunks:
            raise DocumentTextError("No indexable text could be extracted from this file")
    except DocumentTextError as error:
        _fail(db, target, str(error))
        raise IndexingFailed(str(error)) from error

    started = time.monotonic()
    try:
        embedded = embedding_service.embed([chunk.content for chunk in chunks])
    except EmbeddingError as error:
        latency = int((time.monotonic() - started) * 1000)
        _fail(db, target, str(error))
        _record_provider_call(
            db, project_id=project_id, reason="rag.embed",
            model=embedding_service.model, latency_ms=latency,
            success=False, error_code="embedding_error",
            metadata={"sourceId": str(target.id), "source": target.source.kind,
                      "chunks": len(chunks)},
        )
        db.commit()
        raise IndexingFailed(str(error)) from error

    latency = int((time.monotonic() - started) * 1000)

    if len(embedded.vectors) != len(chunks):
        message = "The embedding provider returned a different number of vectors than chunks"
        _fail(db, target, message)
        raise IndexingFailed(message)

    try:
        prepared = [
            PreparedChunk(
                page_number=chunk.page_number,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_count=chunk.token_count,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, embedded.vectors)
        ]
        _assert_source_owned(db, target)
        stored = store.add_chunks(
            db,
            source=target.source,
            project_id=project_id,
            chunks=prepared,
            embedding_model=embedded.model,
            embedding_dim=embedded.dimension,
        )
        indexed_at = datetime.now(timezone.utc)
        values = {
            "index_status": STATUS_READY,
            "indexed_at": indexed_at,
            "index_error": None,
            "index_started_at": None,
        }
        if target.tracks_page_count:
            values["page_count"] = len(pages)
        db.execute(
            update(target.model).where(target.model.id == target.id).values(**values)
        )
        _record_provider_call(
            db, project_id=project_id, reason="rag.embed",
            model=embedded.model, latency_ms=latency, success=True,
            tokens=embedded.total_tokens,
            metadata={"sourceId": str(target.id), "source": target.source.kind,
                      "chunks": stored, "pages": len(pages)},
        )
        db.commit()
    except IndexingSuperseded:
        db.rollback()
        raise
    except Exception as error:  # pragma: no cover - defensive
        _fail(db, target, f"Indexed text could not be stored: {error}")
        raise IndexingFailed(str(error)) from error

    logger.info(
        "indexed %s %s: %s page(s), %s chunk(s)",
        target.label, target.id, len(pages), stored,
    )
    return IndexResult(
        document_id=target.id,
        status=STATUS_READY,
        page_count=len(pages),
        chunk_count=stored,
        indexed_at=indexed_at,
        source=target.source.kind,
    )


def chunk_count(db: Session, document_id: uuid.UUID) -> int:
    return source_chunk_count(db, ChunkSource.from_document(document_id))


def ingested_file_chunk_count(db: Session, file_id: uuid.UUID) -> int:
    return source_chunk_count(db, ChunkSource.from_ingested_file(file_id))


def source_chunk_count(db: Session, source: ChunkSource) -> int:
    return int(
        db.execute(
            select(func.count(DocumentChunk.id)).where(source.column == source.id)
        ).scalar()
        or 0
    )


def index_ingested_file_job(file_id: uuid.UUID, *, force: bool = False) -> None:
    db = SessionLocal()
    try:
        file = db.get(IngestedFile, file_id)
        if file is None:
            return
        index_ingested_file(db, file, force=force)
    except (NotIndexable, IndexingInProgress) as outcome:
        logger.info("indexing file %s not started: %s", file_id, outcome)
    finally:
        db.close()


def index_document_job(document_id: uuid.UUID, *, force: bool = False) -> None:
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            return
        index_document(db, document, force=force)
    except IndexingInProgress as outcome:
        logger.info("indexing document %s not started: %s", document_id, outcome)
    finally:
        db.close()


def should_auto_index_document(document: Document) -> bool:
    size_limit = settings.RAG_MAX_FILE_MB * 1024 * 1024
    return (
        settings.RAG_ENABLED
        and settings.RAG_AUTO_INDEX_ENABLED
        and document.detected_format in {"PDF", "XLSX"}
        and bool(document.storage_key)
        and 0 < (document.file_size_bytes or 0) <= size_limit
    )


def submit_document_index(db: Session, document: Document, *, force: bool = False) -> None:
    enqueue(db, "rag.index_document", {"document_id": document.id, "force": force},
            dedupe_key=f"rag.document:{document.id}", project_id=document.project_id)


_SETTLED_WITH_CONTENT = frozenset({"READY", "PARTIAL"})


def should_auto_index(file: IngestedFile) -> bool:
    return (
        settings.RAG_ENABLED
        and settings.RAG_AUTO_INDEX_ENABLED
        and file.status in _SETTLED_WITH_CONTENT
        and file.duplicate_of_id is None
        and text_source.is_indexable(file)
    )


def submit_ingested_file_index(db: Session, file: IngestedFile, *, force: bool = False) -> None:
    enqueue(db, "rag.index_file", {"file_id": file.id, "force": force},
            dedupe_key=f"rag.index:{file.id}", project_id=file.project_id)
