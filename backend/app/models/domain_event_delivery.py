"""Durable, versioned delivery receipts for committed domain events."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class DomainEventDelivery(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One at-least-once attempt stream for one versioned event handler.

    The unique key is the durable idempotency boundary. A handler upgrade uses
    a new version intentionally; two workers racing to materialize the same
    event cannot create two receipts for the same handler version.
    """

    __tablename__ = "domain_event_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "event_id", "handler_name", "handler_version",
            name="uq_domain_event_delivery_handler",
        ),
        Index(
            "ix_domain_event_delivery_claim",
            "status", "next_attempt_at", "created_at",
        ),
        Index(
            "ix_domain_event_delivery_expired_lease",
            "status", "lease_expires_at",
        ),
        Index(
            "ix_domain_event_delivery_project_status",
            "project_id", "status", "created_at",
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("domain_events.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    handler_name: Mapped[str] = mapped_column(String(120), nullable=False)
    handler_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING", server_default="PENDING", index=True,
    )
    lease_owner: Mapped[str | None] = mapped_column(String(160), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_recovery_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    last_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Redacted operator detail only. Event payloads and exception messages are
    # deliberately never copied here.
    last_error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
