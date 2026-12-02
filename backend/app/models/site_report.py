import uuid
from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from datetime import datetime
from sqlalchemy.dialects.postgresql import JSONB, UUID, ENUM as PG_ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import VoiceProcessingStatus


class SiteReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Daily/ad-hoc site report — can be created via text form or voice recording."""

    __tablename__ = "site_reports"
    __table_args__ = (
        UniqueConstraint("voice_analysis_id", name="uq_site_report_voice_analysis"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_percentage_reported: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    weather_conditions: Mapped[str | None] = mapped_column(String(100), nullable=True)
    workers_count: Mapped[int | None] = mapped_column(nullable=True)
    equipment: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_completed: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_in_progress: Mapped[str | None] = mapped_column(Text, nullable=True)
    delays: Mapped[str | None] = mapped_column(Text, nullable=True)
    issues_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Which discipline the visit covered. A project with several site
    #: engineers of different disciplines produces several reports a day, and
    #: without this they cannot be filtered or routed to the right reviewer.
    discipline_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("disciplines.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", index=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    voice_recording_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("voice_recordings.id", ondelete="SET NULL"), nullable=True
    )
    site_visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_visits.id", ondelete="SET NULL"), nullable=True, unique=True, index=True
    )
    voice_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("voice_analyses.id", ondelete="SET NULL"), nullable=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_report_templates.id", ondelete="SET NULL"), nullable=True
    )
    template_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    template_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    structured_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source_trace: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    missing_required_fields: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    report_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    acknowledged_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="reports")
    task: Mapped["Task"] = relationship(back_populates="site_reports")
    submitted_by: Mapped["User"] = relationship(foreign_keys=[submitted_by_id])
    reviewed_by: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by_id])
    voice_recording: Mapped["VoiceRecording"] = relationship(foreign_keys=[voice_recording_id])
    voice_analysis: Mapped["VoiceAnalysis | None"] = relationship(foreign_keys=[voice_analysis_id])
    template: Mapped["SiteReportTemplate | None"] = relationship(foreign_keys=[template_id])
    acknowledged_by: Mapped["User | None"] = relationship(foreign_keys=[acknowledged_by_id])
    media_assets: Mapped[list["MediaAsset"]] = relationship(back_populates="site_report")

    def __repr__(self) -> str:
        return f"<SiteReport id={self.id} date={self.report_date}>"


class SiteReportTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable company- or independent-project schema; changes create a version."""

    __tablename__ = "site_report_templates"
    __table_args__ = (
        UniqueConstraint("company_id", "name", "version", name="uq_site_report_template_version"),
        UniqueConstraint("project_id", "name", "version", name="uq_project_site_report_template_version"),
        CheckConstraint(
            "(company_id IS NOT NULL AND project_id IS NULL) OR "
            "(company_id IS NULL AND project_id IS NOT NULL)",
            name="ck_site_report_template_single_scope",
        ),
    )

    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # The language belongs to the immutable template version, rather than the
    # viewing user's locale. Reports created from this version therefore keep
    # the administrator-approved language in their saved snapshot and export.
    language: Mapped[str] = mapped_column(
        String(2), nullable=False, default="en", server_default="en"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true", index=True)
    fields: Mapped[list] = mapped_column(JSONB, nullable=False)
    docx_storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    docx_placeholders: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_id])
