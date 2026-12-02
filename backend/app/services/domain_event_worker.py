"""PostgreSQL-backed, at-least-once domain-event delivery worker."""

from __future__ import annotations

import hashlib
import logging
import socket
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Callable
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.ai_governance import DomainEvent
from app.models.domain_event_delivery import DomainEventDelivery
from app.models.project import Project
from app.services.domain_event_contracts import EventEnvelope
from app.services.jobs.deferred import RetryLater
from app.services.domain_event_handlers import (
    HANDLERS,
    HandlerSpec,
    PermanentHandlerError,
    handler_by_identity,
    handlers_for_event,
)

logger = logging.getLogger("uvicorn.error").getChild("domain-events")

PENDING = "PENDING"
RUNNING = "RUNNING"
RETRY = "RETRY"
COMPLETED = "COMPLETED"
DEAD_LETTER = "DEAD_LETTER"
TERMINAL = frozenset({COMPLETED, DEAD_LETTER})


class WorkerInterrupted(RuntimeError):
    """Fault-injection/graceful-interruption marker; leave the lease intact."""


@dataclass
class WorkerReport:
    materialized_events: int = 0
    created_deliveries: int = 0
    claimed: int = 0
    completed: int = 0
    retried: int = 0
    dead_lettered: int = 0
    recovered_leases: int = 0
    interrupted: bool = False
    delivery_ids: list[str] = field(default_factory=list)

    def as_json(self) -> dict:
        return {
            "materializedEvents": self.materialized_events,
            "createdDeliveries": self.created_deliveries,
            "claimed": self.claimed,
            "completed": self.completed,
            "retried": self.retried,
            "deadLettered": self.dead_lettered,
            "recoveredLeases": self.recovered_leases,
            "interrupted": self.interrupted,
            "deliveryIds": self.delivery_ids,
        }


class DomainEventWorker:
    """One bounded worker tick; safe to call from multiple processes."""

    def __init__(
        self,
        *,
        session_factory=SessionLocal,
        handlers: tuple[HandlerSpec, ...] = HANDLERS,
        worker_id: str | None = None,
        batch_size: int | None = None,
        lease_seconds: int | None = None,
        max_attempts: int | None = None,
        backoff_base_seconds: int | None = None,
        backoff_max_seconds: int | None = None,
        stop_requested: Callable[[], bool] | None = None,
        after_handler: Callable[[Session, DomainEventDelivery], None] | None = None,
    ):
        self.session_factory = session_factory
        self.handlers = handlers
        self.worker_id = worker_id or f"{socket.gethostname()}:{id(self)}"
        self.batch_size = batch_size or settings.DOMAIN_EVENT_WORKER_BATCH_SIZE
        self.lease_seconds = lease_seconds or settings.DOMAIN_EVENT_LEASE_SECONDS
        self.max_attempts = max_attempts or settings.DOMAIN_EVENT_MAX_ATTEMPTS
        self.backoff_base_seconds = backoff_base_seconds or settings.DOMAIN_EVENT_BACKOFF_BASE_SECONDS
        self.backoff_max_seconds = backoff_max_seconds or settings.DOMAIN_EVENT_BACKOFF_MAX_SECONDS
        self.stop_requested = stop_requested or (lambda: False)
        self.after_handler = after_handler

    def run_tick(self) -> WorkerReport:
        report = WorkerReport()
        with self.session_factory() as db:
            events, deliveries = self._materialize(db)
            db.commit()
            report.materialized_events = events
            report.created_deliveries = deliveries

        claimed, recovered = self._claim()
        report.claimed = len(claimed)
        report.recovered_leases = recovered
        report.delivery_ids = [str(value) for value in claimed]

        for index, delivery_id in enumerate(claimed):
            if self.stop_requested():
                self._release_unstarted(claimed[index:])
                report.interrupted = True
                break
            try:
                outcome = self._execute(delivery_id)
            except WorkerInterrupted:
                # The claim transaction already committed. Leaving RUNNING with
                # its lease is how another worker detects and recovers a crash.
                report.interrupted = True
                raise
            if outcome == COMPLETED:
                report.completed += 1
            elif outcome == RETRY:
                report.retried += 1
            elif outcome == DEAD_LETTER:
                report.dead_lettered += 1
        return report

    def _materialize(self, db: Session) -> tuple[int, int]:
        events = db.execute(
            select(DomainEvent)
            .where(DomainEvent.status == PENDING)
            .order_by(DomainEvent.created_at, DomainEvent.id)
            .with_for_update(skip_locked=True)
            .limit(self.batch_size)
        ).scalars().all()
        created = 0
        for event in events:
            specs = handlers_for_event(event.event_type, self.handlers)
            for spec in specs:
                exists = db.execute(select(DomainEventDelivery.id).where(
                    DomainEventDelivery.event_id == event.id,
                    DomainEventDelivery.handler_name == spec.name,
                    DomainEventDelivery.handler_version == spec.version,
                )).scalar_one_or_none()
                if exists is not None:
                    continue
                db.add(DomainEventDelivery(
                    event_id=event.id,
                    project_id=event.project_id,
                    handler_name=spec.name,
                    handler_version=spec.version,
                    status=PENDING,
                    max_attempts=self.max_attempts,
                ))
                created += 1
            event.status = "READY" if specs else COMPLETED
            if not specs:
                event.processed_at = _utcnow()
        db.flush()
        return len(events), created

    def _claim(self) -> tuple[list[UUID], int]:
        now = _utcnow()
        lease_until = now + timedelta(seconds=self.lease_seconds)
        with self.session_factory() as db:
            rows = db.execute(
                select(DomainEventDelivery)
                .where(
                    DomainEventDelivery.attempt_count < DomainEventDelivery.max_attempts,
                    or_(
                        and_(
                            DomainEventDelivery.status.in_([PENDING, RETRY]),
                            or_(
                                DomainEventDelivery.next_attempt_at.is_(None),
                                DomainEventDelivery.next_attempt_at <= now,
                            ),
                        ),
                        and_(
                            DomainEventDelivery.status == RUNNING,
                            DomainEventDelivery.lease_expires_at <= now,
                        ),
                    ),
                )
                .order_by(DomainEventDelivery.created_at, DomainEventDelivery.id)
                .with_for_update(skip_locked=True)
                .limit(self.batch_size)
            ).scalars().all()
            recovered = 0
            ids: list[UUID] = []
            for row in rows:
                if row.status == RUNNING:
                    row.lease_recovery_count += 1
                    recovered += 1
                row.status = RUNNING
                row.lease_owner = self.worker_id
                row.lease_expires_at = lease_until
                row.attempt_count += 1
                row.started_at = now
                row.completed_at = None
                row.duration_ms = None
                ids.append(row.id)
            db.commit()
            return ids, recovered

    def _execute(self, delivery_id: UUID) -> str:
        started = perf_counter()
        try:
            with self.session_factory() as db:
                delivery = db.get(DomainEventDelivery, delivery_id)
                if (
                    delivery is None
                    or delivery.status != RUNNING
                    or delivery.lease_owner != self.worker_id
                ):
                    return RETRY
                event = db.get(DomainEvent, delivery.event_id)
                if event is None or event.project_id != delivery.project_id:
                    raise PermanentHandlerError("Delivery scope does not match its event")
                if db.get(Project, event.project_id) is None:
                    raise PermanentHandlerError("The event project no longer exists")
                spec = handler_by_identity(
                    delivery.handler_name, delivery.handler_version, self.handlers,
                )
                if spec is None:
                    raise PermanentHandlerError("The registered handler version is unavailable")
                envelope = EventEnvelope.from_record(event)
                spec.function(db, event, envelope)
                db.flush()
                if self.after_handler is not None:
                    self.after_handler(db, delivery)
                delivery.status = COMPLETED
                delivery.lease_owner = None
                delivery.lease_expires_at = None
                delivery.next_attempt_at = None
                delivery.last_error_code = None
                delivery.last_error_detail = None
                delivery.completed_at = _utcnow()
                delivery.duration_ms = int((perf_counter() - started) * 1000)
                self._refresh_event_status(db, event)
                db.commit()
                return COMPLETED
        except WorkerInterrupted:
            raise
        except RetryLater as deferred:
            return self._defer(delivery_id, deferred.when)
        except BaseException as exc:
            # KeyboardInterrupt/SystemExit behave like a process death: leave
            # the committed lease untouched for expiry recovery.
            if not isinstance(exc, Exception):
                raise
            permanent = isinstance(exc, (PermanentHandlerError, ValueError))
            return self._record_failure(
                delivery_id,
                error_code=type(exc).__name__[:100],
                permanent=permanent,
                duration_ms=int((perf_counter() - started) * 1000),
            )

    def _record_failure(
        self, delivery_id: UUID, *, error_code: str, permanent: bool, duration_ms: int,
    ) -> str:
        with self.session_factory() as db:
            delivery = db.execute(
                select(DomainEventDelivery)
                .where(DomainEventDelivery.id == delivery_id)
                .with_for_update()
            ).scalar_one_or_none()
            if delivery is None:
                return DEAD_LETTER
            # A recovered lease now owned by somebody else must not be changed
            # by a late worker finishing its obsolete attempt.
            if delivery.status != RUNNING or delivery.lease_owner != self.worker_id:
                return delivery.status
            dead = permanent or delivery.attempt_count >= delivery.max_attempts
            delivery.status = DEAD_LETTER if dead else RETRY
            delivery.lease_owner = None
            delivery.lease_expires_at = None
            delivery.duration_ms = duration_ms
            delivery.last_error_code = error_code
            delivery.last_error_detail = "Handler execution failed; inspect application logs by receipt id."
            delivery.completed_at = _utcnow() if dead else None
            delivery.next_attempt_at = None if dead else (
                _utcnow() + self._backoff(delivery.id, delivery.attempt_count)
            )
            event = db.get(DomainEvent, delivery.event_id)
            if event is not None:
                self._refresh_event_status(db, event)
            db.commit()
            logger.warning(
                "domain-event handler failed receipt=%s handler=%s version=%s code=%s terminal=%s",
                delivery.id, delivery.handler_name, delivery.handler_version, error_code, dead,
            )
            return delivery.status

    def _defer(self, delivery_id: UUID, when: datetime) -> str:
        """Schedule a delivery for later without spending an attempt.

        A cooldown is planned waiting, not a failure: counting it against
        `max_attempts` would dead-letter a trailing event after a few
        backoffs, long before the cooldown ends.
        """
        with self.session_factory() as db:
            delivery = db.execute(
                select(DomainEventDelivery)
                .where(DomainEventDelivery.id == delivery_id)
                .with_for_update()
            ).scalar_one_or_none()
            if delivery is None or delivery.status != RUNNING or delivery.lease_owner != self.worker_id:
                return delivery.status if delivery is not None else DEAD_LETTER
            delivery.status = RETRY
            delivery.attempt_count = max(0, delivery.attempt_count - 1)
            delivery.lease_owner = None
            delivery.lease_expires_at = None
            delivery.next_attempt_at = when
            delivery.last_error_code = "DEFERRED_COOLDOWN"
            delivery.last_error_detail = "Agent cooldown; trailing analysis remains pending."
            db.commit()
            return RETRY

    def _refresh_event_status(self, db: Session, event: DomainEvent) -> None:
        deliveries = db.execute(select(DomainEventDelivery).where(
            DomainEventDelivery.event_id == event.id,
        )).scalars().all()
        statuses = {item.status for item in deliveries}
        event.processing_attempts = sum(item.attempt_count for item in deliveries)
        if deliveries and statuses == {COMPLETED}:
            event.status = COMPLETED
            event.processed_at = _utcnow()
            event.error = None
        elif DEAD_LETTER in statuses:
            event.status = DEAD_LETTER
            event.processed_at = _utcnow() if statuses <= TERMINAL else None
            event.error = "One or more handler deliveries reached dead-letter state"
        else:
            event.status = "PROCESSING"
            event.processed_at = None
            event.error = None

    def _backoff(self, delivery_id: UUID, attempt: int) -> timedelta:
        base = min(
            self.backoff_max_seconds,
            self.backoff_base_seconds * (2 ** max(0, attempt - 1)),
        )
        # Stable 0-20% jitter prevents synchronized retries and keeps tests
        # reproducible without patching randomness.
        digest = hashlib.sha256(f"{delivery_id}:{attempt}".encode()).digest()
        jitter = (digest[0] / 255) * 0.20
        return timedelta(seconds=base * (1 + jitter))

    def _release_unstarted(self, delivery_ids: list[UUID]) -> None:
        if not delivery_ids:
            return
        with self.session_factory() as db:
            rows = db.execute(
                select(DomainEventDelivery)
                .where(
                    DomainEventDelivery.id.in_(delivery_ids),
                    DomainEventDelivery.status == RUNNING,
                    DomainEventDelivery.lease_owner == self.worker_id,
                )
                .with_for_update()
            ).scalars().all()
            for row in rows:
                row.status = RETRY
                row.lease_owner = None
                row.lease_expires_at = None
                row.next_attempt_at = _utcnow()
                row.attempt_count = max(0, row.attempt_count - 1)
            db.commit()


def retry_dead_letter(
    db: Session, *, project_id: UUID, delivery_id: UUID,
    handlers: tuple[HandlerSpec, ...] = HANDLERS,
) -> DomainEventDelivery:
    """Requeue one terminal receipt after an authorized endpoint checks RBAC."""
    delivery = db.execute(
        select(DomainEventDelivery)
        .where(
            DomainEventDelivery.id == delivery_id,
            DomainEventDelivery.project_id == project_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if delivery is None:
        raise LookupError("Domain-event delivery not found")
    if delivery.status != DEAD_LETTER:
        raise ValueError("Only a dead-letter delivery may be retried")
    spec = handler_by_identity(delivery.handler_name, delivery.handler_version, handlers)
    if spec is None or not spec.enabled():
        raise ValueError("This handler version is not currently enabled")
    delivery.status = RETRY
    delivery.attempt_count = 0
    delivery.next_attempt_at = _utcnow()
    delivery.lease_owner = None
    delivery.lease_expires_at = None
    delivery.completed_at = None
    delivery.duration_ms = None
    delivery.last_error_code = None
    delivery.last_error_detail = None
    event = db.get(DomainEvent, delivery.event_id)
    if event is not None:
        event.status = "READY"
        event.processed_at = None
        event.error = None
    db.flush()
    return delivery


def queue_health(db: Session, *, project_id: UUID | None = None) -> dict:
    filters = []
    if project_id is not None:
        filters.append(DomainEventDelivery.project_id == project_id)
    counts = dict(db.execute(
        select(DomainEventDelivery.status, func.count(DomainEventDelivery.id))
        .where(*filters)
        .group_by(DomainEventDelivery.status)
    ).all())
    oldest = db.execute(
        select(func.min(DomainEventDelivery.created_at)).where(
            *filters,
            DomainEventDelivery.status.in_([PENDING, RUNNING, RETRY]),
        )
    ).scalar_one()
    average_duration = db.execute(
        select(func.avg(DomainEventDelivery.duration_ms)).where(
            *filters, DomainEventDelivery.duration_ms.is_not(None),
        )
    ).scalar_one()
    lease_recoveries = db.execute(
        select(func.coalesce(func.sum(DomainEventDelivery.lease_recovery_count), 0))
        .where(*filters)
    ).scalar_one()
    now = _utcnow()
    return {
        "pending": counts.get(PENDING, 0),
        "running": counts.get(RUNNING, 0),
        "retry": counts.get(RETRY, 0),
        "completed": counts.get(COMPLETED, 0),
        "deadLetter": counts.get(DEAD_LETTER, 0),
        "queueDelaySeconds": max(0.0, (now - oldest).total_seconds()) if oldest else 0.0,
        "averageHandlerDurationMs": (
            round(float(average_duration), 2) if average_duration is not None else None
        ),
        "leaseRecoveries": int(lease_recoveries),
        "successes": counts.get(COMPLETED, 0),
        "failures": counts.get(RETRY, 0) + counts.get(DEAD_LETTER, 0),
    }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)
