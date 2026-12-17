import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.db.database import Base
from app.models.mixins import UUIDPrimaryKeyMixin

ONE_SOURCE_CONSTRAINT = "ck_document_chunks_exactly_one_source"


class DocumentChunk(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(document_id, ingested_file_id) = 1",
            name=ONE_SOURCE_CONSTRAINT,
        ),
        Index("ix_document_chunks_document_order", "document_id", "chunk_index"),
        Index("ix_document_chunks_ingested_file_order", "ingested_file_id", "chunk_index"),
        Index("ix_document_chunks_project", "project_id"),
        Index("ix_document_chunks_document_page", "document_id", "page_number"),
        Index(
            "ix_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    ingested_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_files.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)

    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)

    embedding: Mapped[list] = mapped_column(
        Vector(settings.RAG_EMBEDDING_DIMENSIONS), nullable=False
    )

    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    document: Mapped["Document"] = relationship(back_populates="chunks")
    ingested_file: Mapped["IngestedFile"] = relationship(back_populates="chunks")

    @property
    def source_id(self) -> uuid.UUID:
        return self.document_id or self.ingested_file_id

    def __repr__(self) -> str:
        return (
            f"<DocumentChunk source={self.source_id} page={self.page_number} "
            f"index={self.chunk_index}>"
        )
