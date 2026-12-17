from __future__ import annotations

import os
import socket
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.jobs.ownership import LeaseLost, assert_owned
from app.models.background_job import (
    ACTIVE_DEDUPE_INDEX,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_REJECTED,
    STATUS_RUNNING,
    STATUS_SUCCEEDED,
    BackgroundJob,
)

CLAIM_LOCK_KEY = 776_120_440

RETRY_BASE_SECONDS = 30


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    kind: str
    payload: dict = field(default_factory=dict)
    attempt: int = 1
    worker: str = ""


def worker_identity() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{threading.current_thread().name}"[:120]


def enqueue(
    db: Session,
    kind: str,
    payload: dict | None = None,
    *,
    dedupe_key: str | None = None,
    project_id: uuid.UUID | None = None,
    max_attempts: int | None = None,
    queue: str | None = None,
) -> uuid.UUID:
    queue = queue or settings.JOB_QUEUE
    values = {
        "id": uuid.uuid4(),
        "queue": queue,
        "kind": kind,
        "payload": _jsonable(payload or {}),
        "dedupe_key": dedupe_key,
        "project_id": project_id,
        "max_attempts": max_attempts or settings.JOB_MAX_ATTEMPTS,
        "status": STATUS_QUEUED,
    }
    statement = insert(BackgroundJob).values(**values)
    if dedupe_key is None:
        return db.execute(statement.returning(BackgroundJob.id)).scalar_one()
    statement = statement.on_conflict_do_nothing(
        index_elements=["queue", "dedupe_key"],
        index_where=text("status IN ('QUEUED', 'RUNNING') AND dedupe_key IS NOT NULL"),
    ).returning(BackgroundJob.id)
    for _ in range(2):
        inserted = db.execute(statement).scalar()
        if inserted is not None:
            return inserted
        live = db.execute(
            text(
                "SELECT id FROM background_jobs WHERE queue = :queue AND dedupe_key = :key "
                "AND status IN ('QUEUED', 'RUNNING')"
            ),
            {"queue": queue, "key": dedupe_key},
        ).scalar()
        if live is not None:
            return live
    raise RuntimeError(f"Could not enqueue {kind!r} with dedupe key {dedupe_key!r}")


def claim(db: Session, *, worker: str, capacity: int, queue: str | None = None) -> ClaimedJob | None:
    queue = queue or settings.JOB_QUEUE
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": CLAIM_LOCK_KEY})
        running = db.execute(
            text("SELECT count(*) FROM background_jobs WHERE queue = :queue AND status = 'RUNNING'"),
            {"queue": queue},
        ).scalar_one()
        if running >= capacity:
            db.rollback()
            return None
        row = db.execute(
            text(
                """
                UPDATE background_jobs SET
                    status = 'RUNNING', attempts = attempts + 1, locked_by = :worker,
                    started_at = now(), heartbeat_at = now(), finished_at = NULL, updated_at = now()
                WHERE id = (
                    SELECT id FROM background_jobs
                    WHERE queue = :queue AND status = 'QUEUED' AND run_after <= now()
                    ORDER BY run_after, created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                RETURNING id, kind, payload, attempts
                """
            ),
            {"queue": queue, "worker": worker},
        ).first()
        db.commit()
    except Exception:
        db.rollback()
        raise
    if row is None:
        return None
    return ClaimedJob(id=row.id, kind=row.kind, payload=dict(row.payload or {}), attempt=row.attempts, worker=worker)


def heartbeat(db: Session, jobs: list[ClaimedJob]) -> None:
    for job in jobs:
        if not isinstance(job, ClaimedJob):
            raise LeaseLost("Heartbeat requires the claimed generation and owner")
        db.execute(text(
            "UPDATE background_jobs SET heartbeat_at=clock_timestamp() "
            "WHERE id=:id AND status='RUNNING' AND attempts=:attempt AND locked_by=:worker "
            "AND heartbeat_at > clock_timestamp()-make_interval(secs => :stale) "
            "AND started_at > clock_timestamp()-make_interval(secs => :maximum)"
        ), {"id": job.id, "attempt": job.attempt, "worker": job.worker,
            "stale": settings.JOB_STALE_SECONDS, "maximum": settings.JOB_MAX_EXECUTION_SECONDS})
    db.commit()


def succeed(db: Session, job: ClaimedJob) -> None:
    assert_owned(db, job)
    db.execute(text(
        "UPDATE background_jobs SET status='SUCCEEDED', finished_at=clock_timestamp(), "
        "locked_by=NULL, last_error=NULL, updated_at=now() WHERE id=:id"
    ), {"id": job.id})
    db.commit()


def reject(db: Session, job: ClaimedJob, reason: str) -> None:
    assert_owned(db, job)
    db.execute(text(
        "UPDATE background_jobs SET status='REJECTED', finished_at=clock_timestamp(), "
        "locked_by=NULL, last_error=:reason, updated_at=now() WHERE id=:id"
    ), {"id": job.id, "reason": reason[:2000]})
    db.commit()


def fail(db: Session, job: ClaimedJob, error: str) -> str:
    assert_owned(db, job)
    row = db.execute(text("SELECT max_attempts FROM background_jobs WHERE id=:id"),
                     {"id": job.id}).first()
    status = _requeue_or_fail(db, job.id, job.attempt, row.max_attempts, error)
    db.commit()
    return status


def defer(db: Session, job: ClaimedJob, when) -> str:
    assert_owned(db, job)
    db.execute(text("UPDATE background_jobs SET status='QUEUED', locked_by=NULL, "
                    "run_after=:when, max_attempts=max_attempts+1 WHERE id=:id"),
               {"id": job.id, "when": when})
    db.commit()
    return STATUS_QUEUED


def reap(db: Session, *, queue: str | None = None, stale_after: int | None = None) -> int:
    queue = queue or settings.JOB_QUEUE
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_after or settings.JOB_STALE_SECONDS)
    rows = db.execute(
        text(
            "SELECT id, attempts, max_attempts, locked_by FROM background_jobs "
            "WHERE queue = :queue AND status = 'RUNNING' AND (heartbeat_at < :cutoff OR started_at < clock_timestamp()-make_interval(secs => :maximum)) "
            "FOR UPDATE SKIP LOCKED"
        ),
        {"queue": queue, "cutoff": cutoff, "maximum": settings.JOB_MAX_EXECUTION_SECONDS},
    ).all()
    for row in rows:
        _requeue_or_fail(
            db, row.id, row.attempts, row.max_attempts,
            f"The worker holding this job ({row.locked_by}) stopped responding.",
        )
    db.commit()
    return len(rows)


def _requeue_or_fail(db: Session, job_id, attempts: int, max_attempts: int, error: str) -> str:
    if attempts < max_attempts:
        delay = RETRY_BASE_SECONDS * (2 ** max(0, attempts - 1))
        db.execute(
            text(
                "UPDATE background_jobs SET status = 'QUEUED', locked_by = NULL, last_error = :error, "
                "run_after = now() + make_interval(secs => :delay), updated_at = now() WHERE id = :id"
            ),
            {"error": error[:2000], "delay": delay, "id": job_id},
        )
        return STATUS_QUEUED
    db.execute(
        text(
            "UPDATE background_jobs SET status = :status, locked_by = NULL, last_error = :error, "
            "finished_at = now(), updated_at = now() WHERE id = :id"
        ),
        {"status": STATUS_FAILED, "error": error[:2000], "id": job_id},
    )
    return STATUS_FAILED


def _jsonable(payload: dict) -> dict:
    return {key: str(value) if isinstance(value, uuid.UUID) else value for key, value in payload.items()}


__all__ = [
    "ACTIVE_DEDUPE_INDEX", "CLAIM_LOCK_KEY", "ClaimedJob", "STATUS_RUNNING",
    "claim", "enqueue", "fail", "heartbeat", "reap", "reject", "succeed", "worker_identity",
]
