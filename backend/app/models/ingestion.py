from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class IngestedFile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ingested_files"
    __table_args__ = (
        Index("ix_ingested_files_project_status", "project_id", "status"),
        Index("ix_ingested_files_project_category", "project_id", "file_category"),
        Index("ix_ingested_files_project_checksum", "project_id", "checksum_sha256"),
        Index("ix_ingested_files_source", "source_entity_type", "source_entity_id"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False,
    )
    parent_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingested_files.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(150), nullable=True)
    detected_format: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    file_category: Mapped[str] = mapped_column(
        String(30), nullable=False, default="OTHER", server_default="OTHER",
    )
    document_kind: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    classification_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}",
    )

    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0",
    )
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingested_files.id", ondelete="SET NULL"), nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UPLOADED", server_default="UPLOADED", index=True,
    )
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    processor_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    metadata_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}",
    )

    source_entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


    index_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="NOT_INDEXED",
        server_default="NOT_INDEXED", index=True,
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    index_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    index_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    processing_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    project: Mapped["Project"] = relationship()
    uploaded_by: Mapped["User"] = relationship(foreign_keys=[uploaded_by_id])
    parent: Mapped["IngestedFile | None"] = relationship(
        back_populates="children", remote_side="IngestedFile.id",
        foreign_keys="IngestedFile.parent_file_id",
    )
    children: Mapped[list["IngestedFile"]] = relationship(
        back_populates="parent", foreign_keys="IngestedFile.parent_file_id",
    )
    jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="file", cascade="all, delete-orphan", passive_deletes=True,
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="ingested_file", cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<IngestedFile id={self.id} category={self.file_category} status={self.status}>"


class IngestionJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        UniqueConstraint(
            "file_id", "job_type", "idempotency_key", name="uq_ingestion_job_idempotency",
        ),
        Index("ix_ingestion_jobs_status", "status"),
    )

    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingested_files.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    job_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PROCESS", server_default="PROCESS",
    )
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="QUEUED", server_default="QUEUED",
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    file: Mapped[IngestedFile] = relationship(back_populates="jobs")

    def __repr__(self) -> str:
        return f"<IngestionJob file={self.file_id} type={self.job_type} status={self.status}>"
