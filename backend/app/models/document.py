import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID, ENUM as PG_ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DocumentType, MediaType


class Document(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "documents"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(250), nullable=False)
    document_type: Mapped[DocumentType] = mapped_column(
        PG_ENUM(DocumentType, name="document_type", create_type=True),
        nullable=False,
        default=DocumentType.OTHER,
        server_default=DocumentType.OTHER.name,
        index=True,
    )
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True, index=True)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


    index_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="NOT_INDEXED",
        server_default="NOT_INDEXED", index=True,
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    index_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    index_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


    detected_format: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    suggested_document_type: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    classification_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")

    project: Mapped["Project"] = relationship(back_populates="documents")
    task: Mapped["Task"] = relationship()
    uploaded_by: Mapped["User"] = relationship(foreign_keys=[uploaded_by_id])
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def download_url(self) -> str:
        return f"/api/v1/documents/{self.id}/download"

    def __repr__(self) -> str:
        return f"<Document id={self.id} title={self.title} type={self.document_type}>"


class MediaAsset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "media_assets"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    site_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_reports.id", ondelete="CASCADE"), nullable=True, index=True
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    media_type: Mapped[MediaType] = mapped_column(
        PG_ENUM(MediaType, name="media_type", create_type=True),
        nullable=False,
        default=MediaType.IMAGE,
        server_default=MediaType.IMAGE.name,
    )
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    caption: Mapped[str | None] = mapped_column(String(500), nullable=True)
    project_stage: Mapped[str | None] = mapped_column(String(100), nullable=True)

    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    project: Mapped["Project"] = relationship()
    task: Mapped["Task"] = relationship(back_populates="media_assets")
    site_report: Mapped["SiteReport"] = relationship(back_populates="media_assets")
    uploaded_by: Mapped["User"] = relationship(foreign_keys=[uploaded_by_id])

    def __repr__(self) -> str:
        return f"<MediaAsset id={self.id} type={self.media_type}>"
