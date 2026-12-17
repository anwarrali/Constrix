from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AgentRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_run_project_agent_created", "project_id", "agent_name", "created_at"),
        Index("ix_agent_run_status_created", "status", "created_at"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)

    trigger_type: Mapped[str] = mapped_column(String(30), nullable=False, default="MANUAL",
                                              server_default="MANUAL", index=True)
    trigger_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("domain_events.id", ondelete="SET NULL"), nullable=True
    )
    trigger_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="SUCCEEDED",
                                        server_default="SUCCEEDED", index=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    tool_calls_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list,
                                                  server_default="[]")
    finding_codes_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list,
                                                     server_default="[]")
    insight_ids_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list,
                                                   server_default="[]")
    finding_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    highest_confidence: Mapped[float | None] = mapped_column(nullable=True)

    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<AgentRun {self.agent_name} {self.status} findings={self.finding_count}>"
