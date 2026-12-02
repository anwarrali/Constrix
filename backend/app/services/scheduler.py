"""Background scheduler for recurring platform jobs.

Deliberately built on asyncio and a PostgreSQL advisory lock rather than a new
broker or scheduler dependency: the API already runs with several uvicorn
workers, and the advisory lock is what stops every worker from dispatching the
same reminder. If the lock is held elsewhere the tick is skipped, not queued.

Two sweeps run on the one loop:

  * **reminders** — `services/reminder_service.py`, every
    `REMINDER_SCHEDULER_INTERVAL_SECONDS`;
  * **the RAG reaper** — `services/rag/maintenance.py`, every
    `RAG_REAPER_INTERVAL_MINUTES`, taking back rows left in INDEXING by a
    worker that died.

One loop rather than two, because a second asyncio task and a second sleep
schedule is a second thing to reason about for work that is measured in
milliseconds. They hold **different** advisory locks, so a slow reminder
sweep on one worker cannot stop the reaper running on another.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy import text

from app.core.config import settings
from app.db.database import SessionLocal, engine
from app.services.reminder_service import evaluate_all_projects

# Uvicorn configures this logger, so scheduler activity is visible in container
# logs without the app installing its own logging configuration.
logger = logging.getLogger("uvicorn.error").getChild("scheduler")

# Arbitrary but stable keys so every worker competes for the same lock.
# Separate keys on purpose: a slow reminder sweep must not delay the reaper.
REMINDER_LOCK_KEY = 776_120_431
RAG_REAPER_LOCK_KEY = 776_120_432
DOMAIN_EVENT_LOCK_KEY = 776_120_433

_task: asyncio.Task | None = None
_last_run: dict = {"startedAt": None, "finishedAt": None, "result": None, "skipped": 0}
_last_reaper_run: dict = {"startedAt": None, "finishedAt": None, "result": None, "skipped": 0}
_last_domain_event_run: dict = {
    "startedAt": None, "finishedAt": None, "result": None, "skipped": 0,
}
_stop_requested = threading.Event()


def run_reminder_tick() -> dict:
    """One reminder sweep. Returns a result dict, or a skip marker if another worker holds the lock.

    The lock lives on its own connection: a PostgreSQL session advisory lock is
    bound to the backend connection, and the ORM session commits once per
    project, which would hand its connection back to the pool mid-sweep.
    """
    lock_connection = engine.connect()
    try:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": REMINDER_LOCK_KEY},
        ).scalar()
        if not acquired:
            return {"skipped": True, "reason": "another worker holds the reminder lock"}
        db = SessionLocal()
        try:
            return evaluate_all_projects(db)
        finally:
            db.close()
    finally:
        try:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": REMINDER_LOCK_KEY})
            lock_connection.commit()
        finally:
            lock_connection.close()


def run_rag_reaper_tick() -> dict:
    """One stale-index sweep, guarded by its own advisory lock.

    Same shape as the reminder tick and for the same reason: several uvicorn
    workers each run this loop, and exactly one should do the work. The lock
    lives on its own connection because the ORM session commits inside the
    sweep, which would hand its connection back to the pool mid-run.

    Deferred import: `rag.maintenance` pulls in the models and the processing
    pool, and the scheduler module is imported at application start whether or
    not RAG is enabled.
    """
    from app.services.rag.maintenance import recover_stale_jobs

    lock_connection = engine.connect()
    try:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": RAG_REAPER_LOCK_KEY},
        ).scalar()
        if not acquired:
            return {"skipped": True, "reason": "another worker holds the reaper lock"}
        db = SessionLocal()
        try:
            report = recover_stale_jobs(db)
            return {
                "documents": report.documents,
                "files": report.files,
                "jobs": report.jobs,
                "total": report.total,
            }
        finally:
            db.close()
    finally:
        try:
            lock_connection.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": RAG_REAPER_LOCK_KEY},
            )
            lock_connection.commit()
        finally:
            lock_connection.close()


def run_domain_event_tick() -> dict:
    """One durable event batch, guarded across all API worker processes."""
    from app.services.domain_event_worker import DomainEventWorker

    lock_connection = engine.connect()
    try:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": DOMAIN_EVENT_LOCK_KEY},
        ).scalar()
        if not acquired:
            return {"skipped": True, "reason": "another worker holds the domain-event lock"}
        return DomainEventWorker(stop_requested=_stop_requested.is_set).run_tick().as_json()
    finally:
        try:
            lock_connection.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": DOMAIN_EVENT_LOCK_KEY},
            )
            lock_connection.commit()
        finally:
            lock_connection.close()


async def _loop() -> None:
    reminder_interval = max(60, settings.REMINDER_SCHEDULER_INTERVAL_SECONDS)
    reaper_interval = max(60, settings.RAG_REAPER_INTERVAL_MINUTES * 60)
    event_interval = max(1, settings.DOMAIN_EVENT_WORKER_INTERVAL_SECONDS)
    enabled_intervals = []
    if settings.REMINDER_SCHEDULER_ENABLED:
        enabled_intervals.append(reminder_interval)
    if settings.RAG_REAPER_ENABLED:
        enabled_intervals.append(min(60, reaper_interval))
    if settings.DOMAIN_EVENT_WORKER_ENABLED:
        enabled_intervals.append(event_interval)
    interval = min(enabled_intervals) if enabled_intervals else 60
    since_reminder = reminder_interval
    since_reaper = 0.0
    since_events = event_interval
    # Stagger the first sweep so a rolling restart does not have every worker
    # wake at the same instant.
    await asyncio.sleep(min(30, interval))
    while True:
        if settings.REMINDER_SCHEDULER_ENABLED and since_reminder >= reminder_interval:
            since_reminder = 0.0
            started = datetime.now(timezone.utc)
            try:
                result = await asyncio.to_thread(run_reminder_tick)
                if result.get("skipped"):
                    _last_run["skipped"] += 1
                else:
                    _last_run.update({"startedAt": started, "finishedAt": datetime.now(timezone.utc), "result": result})
                    if result.get("created"):
                        logger.info("reminder sweep created %s reminder(s) across %s project(s)",
                                    result["created"], result["projects"])
            except asyncio.CancelledError:
                raise
            except Exception:
                # A failed sweep must never kill the loop; the next tick retries.
                logger.exception("reminder sweep failed")

        if settings.RAG_REAPER_ENABLED and since_reaper >= reaper_interval:
            since_reaper = 0.0
            reaper_started = datetime.now(timezone.utc)
            try:
                result = await asyncio.to_thread(run_rag_reaper_tick)
                if result.get("skipped"):
                    _last_reaper_run["skipped"] += 1
                else:
                    _last_reaper_run.update({
                        "startedAt": reaper_started,
                        "finishedAt": datetime.now(timezone.utc),
                        "result": result,
                    })
                    if result.get("total"):
                        logger.info(
                            "RAG reaper recovered %s stranded indexing run(s)",
                            result["total"],
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                # Same rule as above: a failed sweep must not kill the loop.
                logger.exception("RAG stale-index sweep failed")

        if settings.DOMAIN_EVENT_WORKER_ENABLED and since_events >= event_interval:
            since_events = 0.0
            event_started = datetime.now(timezone.utc)
            try:
                result = await asyncio.to_thread(run_domain_event_tick)
                if result.get("skipped"):
                    _last_domain_event_run["skipped"] += 1
                else:
                    _last_domain_event_run.update({
                        "startedAt": event_started,
                        "finishedAt": datetime.now(timezone.utc),
                        "result": result,
                    })
                    if result.get("claimed") or result.get("deadLettered"):
                        logger.info(
                            "domain-event tick claimed=%s completed=%s retry=%s dead=%s",
                            result.get("claimed", 0), result.get("completed", 0),
                            result.get("retried", 0), result.get("deadLettered", 0),
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("domain-event worker tick failed")

        await asyncio.sleep(interval)
        since_reminder += interval
        since_reaper += interval
        since_events += interval


def start() -> None:
    global _task
    if not any((
        settings.REMINDER_SCHEDULER_ENABLED,
        settings.RAG_REAPER_ENABLED,
        settings.DOMAIN_EVENT_WORKER_ENABLED,
    )):
        logger.info("background scheduler disabled by configuration")
        return
    if _task and not _task.done():
        return
    _stop_requested.clear()
    _task = asyncio.create_task(_loop(), name="platform-scheduler")
    logger.info(
        "background scheduler started (reminders=%s, rag_reaper=%s, domain_events=%s)",
        settings.REMINDER_SCHEDULER_ENABLED,
        settings.RAG_REAPER_ENABLED,
        settings.DOMAIN_EVENT_WORKER_ENABLED,
    )


async def stop() -> None:
    global _task
    _stop_requested.set()
    if _task and not _task.done():
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
    _task = None


def status() -> dict:
    return {
        "enabled": settings.REMINDER_SCHEDULER_ENABLED,
        "intervalSeconds": settings.REMINDER_SCHEDULER_INTERVAL_SECONDS,
        "running": bool(_task and not _task.done()),
        "lastRun": _last_run,
        "ragReaper": {
            "enabled": settings.RAG_REAPER_ENABLED,
            "intervalMinutes": settings.RAG_REAPER_INTERVAL_MINUTES,
            "staleAfterMinutes": settings.RAG_INDEX_STALE_MINUTES,
            "lastRun": _last_reaper_run,
        },
        "domainEvents": {
            "enabled": settings.DOMAIN_EVENT_WORKER_ENABLED,
            "intervalSeconds": settings.DOMAIN_EVENT_WORKER_INTERVAL_SECONDS,
            "batchSize": settings.DOMAIN_EVENT_WORKER_BATCH_SIZE,
            "leaseSeconds": settings.DOMAIN_EVENT_LEASE_SECONDS,
            "lastRun": _last_domain_event_run,
        },
    }
