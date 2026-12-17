from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from time import perf_counter

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.ingestion import IngestedFile
from app.models.rag_job import (
    ACTIVE_STATUSES, STATUS_COMPLETED, STATUS_FAILED, STATUS_PARTIAL,
    STATUS_QUEUED, STATUS_RUNNING, RagIndexJob,
)
from app.services.jobs import enqueue
from app.services.rag import ingestion
from app.services.rag.ingestion import (
    STATUS_INDEXING, STATUS_READY,
    IndexingFailed, IndexingInProgress, NotIndexable,
)

logger = logging.getLogger("uvicorn.error").getChild("rag.maintenance")

SCOPE_STALE = "STALE"
SCOPE_FAILED = "FAILED"
SCOPE_ALL = "ALL"
SCOPES = (SCOPE_STALE, SCOPE_FAILED, SCOPE_ALL)

ERROR_ALREADY_RUNNING = "REINDEX_ALREADY_RUNNING"
ERROR_ATTEMPT_LIMIT = "REINDEX_ATTEMPT_LIMIT"
ERROR_TOO_MANY_SOURCES = "REINDEX_TOO_MANY_SOURCES"
ERROR_RUN_FAILED = "REINDEX_RUN_FAILED"

STALE_RECOVERY_REASON = (
    "Indexing was interrupted and did not finish. The text was left unchanged; "
    "retry to index it again."
)


class ReindexRefused(Exception):
    def __init__(self, code: str, detail: str):
        self.code = code
        self.detail = detail
        super().__init__(detail)


def _stale_chunk_predicate():
    return or_(
        DocumentChunk.embedding_model != settings.OPENAI_EMBEDDING_MODEL,
        DocumentChunk.embedding_dim != settings.RAG_EMBEDDING_DIMENSIONS,
    )


def source_needs_reembedding(db: Session, source) -> bool:
    column = (
        DocumentChunk.document_id if isinstance(source, Document)
        else DocumentChunk.ingested_file_id
    )
    return db.execute(
        select(func.count(DocumentChunk.id))
        .where(column == source.id, _stale_chunk_predicate())
    ).scalar() > 0


def project_reembedding_summary(db: Session, project_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(
            DocumentChunk.embedding_model,
            DocumentChunk.embedding_dim,
            func.count(DocumentChunk.id),
        )
        .where(DocumentChunk.project_id == project_id)
        .group_by(DocumentChunk.embedding_model, DocumentChunk.embedding_dim)
    ).all()

    current = settings.OPENAI_EMBEDDING_MODEL
    dimensions = settings.RAG_EMBEDDING_DIMENSIONS
    stale = sum(count for model, dim, count in rows
                if model != current or dim != dimensions)
    return {
        "configuredModel": current,
        "configuredDimensions": dimensions,
        "totalChunks": sum(count for _, _, count in rows),
        "staleChunks": stale,
        "needsReembedding": stale > 0,
        "models": [
            {"model": model, "dimensions": dim, "chunks": count,
             "current": model == current and dim == dimensions}
            for model, dim, count in rows
        ],
    }


@dataclass(frozen=True)
class _Source:
    kind: str
    id: uuid.UUID

    @property
    def label(self) -> str:
        return "document" if self.kind == "DOCUMENT" else "file"


def _stale_source_ids(db: Session, project_id: uuid.UUID, column):
    return select(column).where(
        DocumentChunk.project_id == project_id,
        column.is_not(None),
        _stale_chunk_predicate(),
    ).distinct()


def eligible_sources(
    db: Session, project_id: uuid.UUID, *, scope: str = SCOPE_STALE
) -> list[_Source]:
    if scope not in SCOPES:
        raise ValueError(f"unknown reindex scope {scope!r}")

    sources: list[_Source] = []
    for kind, model, column in (
        ("DOCUMENT", Document, DocumentChunk.document_id),
        ("INGESTED_FILE", IngestedFile, DocumentChunk.ingested_file_id),
    ):
        query = select(model.id).where(model.project_id == project_id)
        if scope == SCOPE_STALE:
            query = query.where(
                model.index_status == STATUS_READY,
                model.id.in_(_stale_source_ids(db, project_id, column)),
            )
        elif scope == SCOPE_FAILED:
            query = query.where(model.index_status == ingestion.STATUS_FAILED)
        else:
            query = query.where(
                model.index_status.in_([STATUS_READY, ingestion.STATUS_FAILED])
            )
        sources.extend(
            _Source(kind=kind, id=row[0])
            for row in db.execute(query.order_by(model.created_at, model.id)).all()
        )
    return sources


@dataclass
class SourceOutcome:
    source: _Source
    status: str
    chunk_count: int = 0
    reason: str | None = None


def reindex_source(db: Session, source: _Source, *, force: bool = False) -> SourceOutcome:
    row = db.get(Document if source.kind == "DOCUMENT" else IngestedFile, source.id)
    if row is None:
        return SourceOutcome(source, "SKIPPED", reason="no longer exists")

    try:
        if source.kind == "DOCUMENT":
            result = ingestion.index_document(db, row, force=force)
        else:
            result = ingestion.index_ingested_file(db, row, force=force)
    except NotIndexable as error:
        return SourceOutcome(source, "SKIPPED", reason=str(error))
    except IndexingInProgress:
        return SourceOutcome(source, "SKIPPED", reason="already being indexed")
    except IndexingFailed as error:
        return SourceOutcome(source, "FAILED", reason=str(error))
    except Exception as error:  # pragma: no cover - defensive
        logger.exception("[RAG] re-index of %s %s raised", source.label, source.id)
        db.rollback()
        return SourceOutcome(source, "FAILED", reason=f"{type(error).__name__}")

    return SourceOutcome(source, "SUCCEEDED", chunk_count=result.chunk_count)


def request_project_reindex(
    db: Session, *, project_id: uuid.UUID, requested_by_id: uuid.UUID,
    scope: str = SCOPE_STALE,
) -> RagIndexJob:
    if scope not in SCOPES:
        raise ValueError(f"unknown reindex scope {scope!r}")

    sources = eligible_sources(db, project_id, scope=scope)
    if len(sources) > settings.RAG_REINDEX_MAX_SOURCES:
        raise ReindexRefused(
            ERROR_TOO_MANY_SOURCES,
            f"{len(sources)} sources exceed the {settings.RAG_REINDEX_MAX_SOURCES} "
            "limit for one run. Re-index in narrower scopes, or raise the limit "
            "deliberately.",
        )

    job = RagIndexJob(
        project_id=project_id, requested_by_id=requested_by_id, scope=scope,
        status=STATUS_QUEUED, total_sources=len(sources),
        embedding_model=settings.OPENAI_EMBEDDING_MODEL,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise ReindexRefused(
            ERROR_ALREADY_RUNNING,
            "A re-index is already running for this project. Wait for it to "
            "finish, or read its status.",
        ) from error
    return job


def run_project_reindex(job_id: uuid.UUID) -> None:
    db = SessionLocal()
    started = perf_counter()
    try:
        job = db.get(RagIndexJob, job_id)
        if job is None:
            return
        if job.status != STATUS_QUEUED:
            logger.info("[RAG] reindex job %s is %s; not starting", job_id, job.status)
            return
        if job.attempt > settings.RAG_REINDEX_MAX_ATTEMPTS:
            _settle(db, job, STATUS_FAILED, started,
                    code=ERROR_ATTEMPT_LIMIT,
                    message=f"gave up after {job.attempt - 1} attempts")
            return

        project_id = job.project_id
        scope = job.scope
        job.status = STATUS_RUNNING
        job.started_at = datetime.now(timezone.utc)
        job.embedding_model = settings.OPENAI_EMBEDDING_MODEL
        db.commit()

        sources = eligible_sources(db, project_id, scope=scope)
        job = db.get(RagIndexJob, job_id)
        job.total_sources = len(sources)
        db.commit()

        logger.info(
            "[RAG] reindex started: project=%s scope=%s sources=%s model=%s",
            project_id, scope, len(sources), settings.OPENAI_EMBEDDING_MODEL,
        )

        succeeded = failed = skipped = chunks = 0
        for source in sources:
            outcome = reindex_source(db, source)
            if outcome.status == "SUCCEEDED":
                succeeded += 1
                chunks += outcome.chunk_count
            elif outcome.status == "FAILED":
                failed += 1
                logger.warning(
                    "[RAG] reindex could not process %s %s: %s",
                    source.label, source.id, outcome.reason,
                )
            else:
                skipped += 1

            job = db.get(RagIndexJob, job_id)
            job.processed_sources = succeeded + failed + skipped
            job.succeeded_sources = succeeded
            job.failed_sources = failed
            job.skipped_sources = skipped
            job.chunk_count = chunks
            db.commit()

        job = db.get(RagIndexJob, job_id)
        if failed and succeeded:
            status = STATUS_PARTIAL
        elif failed:
            status = STATUS_FAILED
        else:
            status = STATUS_COMPLETED
        _settle(
            db, job, status, started,
            code=ERROR_RUN_FAILED if status == STATUS_FAILED else None,
            message=f"{failed} of {len(sources)} sources failed" if failed else None,
        )
        logger.info(
            "[RAG] reindex finished: project=%s status=%s succeeded=%s failed=%s "
            "skipped=%s chunks=%s",
            project_id, status, succeeded, failed, skipped, chunks,
        )
    except Exception as error:  # pragma: no cover - defensive
        logger.exception("[RAG] reindex job %s failed", job_id)
        db.rollback()
        job = db.get(RagIndexJob, job_id)
        if job is not None and job.is_active:
            _settle(db, job, STATUS_FAILED, started,
                    code=ERROR_RUN_FAILED, message=f"{type(error).__name__}: {error}")
    finally:
        db.close()


def _settle(db: Session, job: RagIndexJob, status: str, started: float,
            *, code: str | None = None, message: str | None = None) -> None:
    job.status = status
    job.completed_at = datetime.now(timezone.utc)
    job.duration_ms = int((perf_counter() - started) * 1000)
    job.failure_code = code
    job.failure_message = (message or "")[:2000] or None
    db.commit()


def submit_project_reindex(db: Session, job: RagIndexJob) -> None:
    enqueue(db, "rag.project_reindex", {"job_id": job.id},
            dedupe_key=f"rag.reindex:{job.id}", project_id=job.project_id)


@dataclass
class RecoveryReport:
    documents: int = 0
    files: int = 0
    jobs: int = 0
    details: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.documents + self.files + self.jobs


def _stale_cutoff() -> datetime:
    return datetime.now(timezone.utc) - timedelta(
        minutes=max(1, settings.RAG_INDEX_STALE_MINUTES)
    )


def recover_stale_jobs(db: Session) -> RecoveryReport:
    cutoff = _stale_cutoff()
    report = RecoveryReport()

    for model, attribute in ((Document, "documents"), (IngestedFile, "files")):
        stale = db.execute(
            select(model.id).where(
                model.index_status == STATUS_INDEXING,
                or_(model.index_started_at < cutoff, model.index_started_at.is_(None)),
            )
        ).scalars().all()
        if not stale:
            continue
        db.execute(
            update(model).where(model.id.in_(stale)).values(
                index_status=ingestion.STATUS_FAILED,
                index_error=STALE_RECOVERY_REASON,
                index_started_at=None,
                indexed_at=None,
            )
        )
        setattr(report, attribute, len(stale))
        report.details.extend(f"{model.__name__.lower()}:{item}" for item in stale)

    stale_jobs = db.execute(
        select(RagIndexJob).where(
            RagIndexJob.status == STATUS_RUNNING,
            or_(RagIndexJob.started_at < cutoff, RagIndexJob.started_at.is_(None)),
        )
    ).scalars().all()
    for job in stale_jobs:
        if job.attempt >= settings.RAG_REINDEX_MAX_ATTEMPTS:
            job.status = STATUS_FAILED
            job.failure_code = ERROR_ATTEMPT_LIMIT
            job.failure_message = (
                f"interrupted {job.attempt} times; not retried again"
            )
            job.completed_at = datetime.now(timezone.utc)
        else:
            job.status = STATUS_QUEUED
            job.attempt += 1
            job.started_at = None
            job.failure_code = None
            job.failure_message = None
            submit_project_reindex(db, job)
        report.jobs += 1
        report.details.append(f"ragindexjob:{job.id}")

    db.commit()

    if report.total:
        logger.info(
            "[RAG] recovered %s stranded indexing run(s) older than %s minutes: %s",
            report.total, settings.RAG_INDEX_STALE_MINUTES, ", ".join(report.details[:50]),
        )
    return report


def latest_job(db: Session, project_id: uuid.UUID) -> RagIndexJob | None:
    return db.execute(
        select(RagIndexJob)
        .where(RagIndexJob.project_id == project_id)
        .order_by(RagIndexJob.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def active_job(db: Session, project_id: uuid.UUID) -> RagIndexJob | None:
    return db.execute(
        select(RagIndexJob).where(
            RagIndexJob.project_id == project_id,
            RagIndexJob.status.in_(ACTIVE_STATUSES),
        )
    ).scalar_one_or_none()
