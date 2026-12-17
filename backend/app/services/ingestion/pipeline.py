from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from time import perf_counter

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.ingestion import IngestedFile, IngestionJob
from app.services.jobs import enqueue
from app.services.file_intelligence import text_sample
from app.services.ingestion import state
from app.services.ingestion.categories import FileCategory, classify_file
from app.services.ingestion.contracts import ProcessorContext, ProcessorOutcome
from app.services.ingestion.errors import (
    PROCESSING_FAILED, STORAGE_UNAVAILABLE, IngestionRejected, ProcessingError,
)
from app.services.ingestion.processors import build_registry
from app.services.ingestion.validation import (
    INGEST_CATEGORY, sanitize_filename, validate_bytes,
)
from app.services.private_storage import private_storage

logger = logging.getLogger("uvicorn.error").getChild("ingestion.pipeline")

registry = build_registry()

CLASSIFY_HEAD_BYTES = 1024 * 1024


def _storage_key(filename: str) -> str:
    return f"{INGEST_CATEGORY}/{uuid.uuid4()}_{filename}"


def _classify_stored(file: IngestedFile) -> None:
    head = b""
    try:
        with private_storage.open(file.storage_key) as handle:
            head = handle.read(CLASSIFY_HEAD_BYTES)
    except (OSError, ValueError):
        logger.exception("[Ingestion] could not read %s for classification", file.id)

    sample = None
    try:
        with private_storage.local_path(file.storage_key) as path:
            sample = text_sample(path, "PDF") if head.startswith(b"%PDF-") else None
    except Exception:  # pragma: no cover - sampling is advisory
        sample = None

    result = classify_file(
        filename=file.original_filename, head=head, text_sample=sample,
    )
    file.detected_format = result.detected_format
    file.file_category = result.category.value
    file.document_kind = result.document_kind
    file.classification_json = result.classification_json


def _mark_duplicate(db: Session, file: IngestedFile) -> None:
    if not file.checksum_sha256:
        return
    earlier = (
        db.query(IngestedFile)
        .filter(
            IngestedFile.project_id == file.project_id,
            IngestedFile.checksum_sha256 == file.checksum_sha256,
            IngestedFile.id != file.id,
        )
        .order_by(IngestedFile.created_at.asc())
        .first()
    )
    if earlier is not None:
        file.duplicate_of_id = earlier.duplicate_of_id or earlier.id


def _transition(file: IngestedFile, target: str) -> None:
    state.assert_transition(file.status, target)
    file.status = target
    file.progress = state.PROGRESS.get(target, file.progress)


async def register_upload(
    db: Session,
    *,
    project_id: uuid.UUID,
    uploader_id: uuid.UUID,
    upload: UploadFile,
) -> IngestedFile:
    original = (upload.filename or "file")[:255]
    storage_key, size = await private_storage.save(upload, INGEST_CATEGORY)

    file = IngestedFile(
        project_id=project_id,
        uploaded_by_id=uploader_id,
        original_filename=original,
        normalized_filename=sanitize_filename(original),
        content_type=(upload.content_type or "").split(";", 1)[0].strip() or None,
        file_size_bytes=size,
        storage_key=storage_key,
        file_category=FileCategory.OTHER.value,
        status=state.UPLOADED,
        progress=state.PROGRESS[state.UPLOADED],
    )
    try:
        _transition(file, state.VALIDATING)
        with private_storage.local_path(storage_key) as path:
            from app.services.ifc_parser import content_hash

            file.checksum_sha256 = content_hash(path)
        _classify_stored(file)
        _transition(file, state.CLASSIFIED)
        db.add(file)
        db.flush()
        _mark_duplicate(db, file)
    except Exception:
        private_storage.delete(storage_key)
        raise
    return file


def register_bytes(
    db: Session,
    *,
    project_id: uuid.UUID,
    uploader_id: uuid.UUID,
    filename: str,
    payload: bytes,
    parent: IngestedFile | None = None,
    depth: int = 0,
    package_path: str | None = None,
) -> IngestedFile:
    safe = sanitize_filename(filename)
    validate_bytes(filename=safe, payload=payload)

    storage_key = _storage_key(safe)
    try:
        with private_storage.writable_local_path(storage_key) as target:
            target.write_bytes(payload)
    except (OSError, ValueError) as exc:
        raise IngestionRejected(STORAGE_UNAVAILABLE, str(exc)) from exc

    file = IngestedFile(
        project_id=project_id,
        uploaded_by_id=uploader_id,
        parent_file_id=parent.id if parent else None,
        original_filename=filename[:255],
        normalized_filename=safe,
        content_type=None,
        file_size_bytes=len(payload),
        storage_key=storage_key,
        file_category=FileCategory.OTHER.value,
        status=state.UPLOADED,
        progress=state.PROGRESS[state.UPLOADED],
    )
    try:
        _transition(file, state.VALIDATING)
        from app.services.ifc_parser import content_hash

        with private_storage.local_path(storage_key) as path:
            file.checksum_sha256 = content_hash(path)
        _classify_stored(file)
        if package_path:
            file.classification_json = {
                **file.classification_json, "packagePath": package_path,
            }
        _transition(file, state.CLASSIFIED)
        db.add(file)
        db.flush()
        _mark_duplicate(db, file)
    except Exception:
        private_storage.delete(storage_key)
        raise
    return file


def queue(db: Session, file: IngestedFile) -> IngestionJob:
    _transition(file, state.QUEUED)
    key = f"process-{file.checksum_sha256 or file.id}"
    job = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.file_id == file.id,
            IngestionJob.job_type == "PROCESS",
            IngestionJob.idempotency_key == key,
        )
        .first()
    )
    if job is None:
        job = IngestionJob(file_id=file.id, job_type="PROCESS", idempotency_key=key,
                           status="QUEUED", attempt=1)
        db.add(job)
    else:
        job.status = "QUEUED"
        job.attempt += 1
        job.started_at = None
        job.completed_at = None
        job.duration_ms = None
        job.failure_code = None
        job.failure_message = None
    file.error_code = None
    file.error_message = None
    db.flush()
    return job


def _settle(db: Session, file: IngestedFile, job: IngestionJob | None,
            outcome: ProcessorOutcome, started: float) -> None:
    _transition(file, outcome.status)
    file.metadata_json = outcome.metadata or {}
    file.error_code = outcome.error_code
    file.error_message = (outcome.error_message or "")[:4000] or None
    file.processing_completed_at = datetime.now(timezone.utc)
    if job is not None:
        job.status = "FAILED" if outcome.status == state.FAILED else "COMPLETED"
        job.completed_at = file.processing_completed_at
        job.duration_ms = int((perf_counter() - started) * 1000)
        job.failure_code = outcome.error_code if outcome.status == state.FAILED else None
        job.failure_message = file.error_message if outcome.status == state.FAILED else None


def run(db: Session, file: IngestedFile, *, depth: int = 0) -> IngestedFile:
    job = (
        db.query(IngestionJob)
        .filter(IngestionJob.file_id == file.id, IngestionJob.job_type == "PROCESS")
        .order_by(IngestionJob.created_at.desc())
        .first()
    )
    if file.status in {state.CLASSIFIED, state.READY, state.PARTIAL, state.FAILED}:
        job = queue(db, file)

    processor = registry.select(file)
    file.processor_name = processor.name
    file.processing_started_at = datetime.now(timezone.utc)
    started = perf_counter()
    if job is not None:
        job.status = "RUNNING"
        job.started_at = file.processing_started_at
    _transition(file, state.PROCESSING)
    db.flush()

    context = ProcessorContext(db=db, file=file, storage=private_storage, depth=depth)
    try:
        outcome = processor.process(context)
    except ProcessingError as exc:
        outcome = ProcessorOutcome.failed(exc.code, detail=exc.detail)
    except IngestionRejected as exc:
        outcome = ProcessorOutcome.failed(exc.code, detail=exc.detail)
    except Exception as exc:
        logger.exception("[Ingestion] processor %r failed on %s", processor.name, file.id)
        outcome = ProcessorOutcome.failed(
            PROCESSING_FAILED, detail=f"{type(exc).__name__}: {exc}",
        )

    _settle(db, file, job, outcome, started)
    _queue_indexing(db, file)
    return file


def _queue_indexing(db: Session, file: IngestedFile) -> None:
    from app.services.rag import ingestion as rag_ingestion

    if rag_ingestion.should_auto_index(file):
        rag_ingestion.submit_ingested_file_index(db, file)


def process_file(file_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        file = db.get(IngestedFile, file_id)
        if file is None:
            return
        run(db, file)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("[Ingestion] processing run failed for %s", file_id)
        _record_run_failure(file_id, exc)
        raise
    finally:
        db.close()


def _record_run_failure(file_id: uuid.UUID, exc: Exception) -> None:
    db = SessionLocal()
    try:
        file = db.get(IngestedFile, file_id)
        if file is None or not state.can_transition(file.status, state.FAILED):
            return
        job = (
            db.query(IngestionJob)
            .filter(IngestionJob.file_id == file.id, IngestionJob.job_type == "PROCESS")
            .order_by(IngestionJob.created_at.desc())
            .first()
        )
        outcome = ProcessorOutcome.failed(PROCESSING_FAILED, detail=f"{type(exc).__name__}: {exc}")
        _settle(db, file, job, outcome, perf_counter())
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("[Ingestion] could not record the failed run for %s", file_id)
    finally:
        db.close()


def submit(db: Session, file: IngestedFile) -> None:
    enqueue(db, "ingestion.process_file", {"file_id": file.id},
            dedupe_key=f"ingestion:{file.id}", project_id=file.project_id)


def dispatch(db: Session, file: IngestedFile) -> IngestedFile:
    queue(db, file)
    if not settings.INGESTION_BACKGROUND_PROCESSING_ENABLED:
        run(db, file)
    return file
