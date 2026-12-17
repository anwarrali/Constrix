from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_PARTIAL = "PARTIAL"
STATUS_FAILED = "FAILED"

ACTIVE_STATUSES = (STATUS_QUEUED, STATUS_RUNNING)
SETTLED_STATUSES = (STATUS_COMPLETED, STATUS_PARTIAL, STATUS_FAILED)

ACTIVE_JOB_INDEX = "ix_rag_index_jobs_one_active_per_project"


class RagIndexJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "rag_index_jobs"
    __table_args__ = (
        Index(
            ACTIVE_JOB_INDEX,
            "project_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'RUNNING')"),
        ),
        Index("ix_rag_index_jobs_status", "status"),
        Index("ix_rag_index_jobs_project_created", "project_id", "created_at"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    requested_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False,
    )

    scope: Mapped[str] = mapped_column(
        String(20), nullable=False, default="STALE", server_default="STALE",
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=STATUS_QUEUED,
        server_default=STATUS_QUEUED,
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    total_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    processed_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    succeeded_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    skipped_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    embedding_model: Mapped[str | None] = mapped_column(String(100), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    failure_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship()
    requested_by: Mapped["User"] = relationship(foreign_keys=[requested_by_id])

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    def __repr__(self) -> str:
        return f"<RagIndexJob project={self.project_id} status={self.status}>"
