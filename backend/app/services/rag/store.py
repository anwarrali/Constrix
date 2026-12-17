from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Protocol, Sequence

from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document_chunk import DocumentChunk

logger = logging.getLogger("uvicorn.error").getChild("rag.store")


class VectorDimensionMismatch(ValueError):
    pass


@dataclass(frozen=True)
class ChunkSource:
    document_id: uuid.UUID | None = None
    ingested_file_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if (self.document_id is None) == (self.ingested_file_id is None):
            raise ValueError(
                "a chunk source is exactly one of document_id or ingested_file_id"
            )

    @classmethod
    def from_document(cls, document_id: uuid.UUID) -> "ChunkSource":
        return cls(document_id=document_id)

    @classmethod
    def from_ingested_file(cls, ingested_file_id: uuid.UUID) -> "ChunkSource":
        return cls(ingested_file_id=ingested_file_id)

    @property
    def id(self) -> uuid.UUID:
        return self.document_id or self.ingested_file_id

    @property
    def column(self):
        return (
            DocumentChunk.document_id if self.document_id is not None
            else DocumentChunk.ingested_file_id
        )

    @property
    def kind(self) -> str:
        return "DOCUMENT" if self.document_id is not None else "INGESTED_FILE"


@dataclass(frozen=True)
class PreparedChunk:
    page_number: int
    chunk_index: int
    content: str
    token_count: int
    embedding: list[float]


@dataclass(frozen=True)
class ScoredChunk:
    chunk_id: uuid.UUID
    source: ChunkSource
    page_number: int
    chunk_index: int
    content: str
    score: float

    @property
    def document_id(self) -> uuid.UUID | None:
        return self.source.document_id

    @property
    def ingested_file_id(self) -> uuid.UUID | None:
        return self.source.ingested_file_id


class VectorStore(Protocol):
    def add_chunks(
        self,
        db: Session,
        *,
        source: ChunkSource,
        project_id: uuid.UUID,
        chunks: Sequence[PreparedChunk],
        embedding_model: str,
        embedding_dim: int,
    ) -> int:
        pass

    def search(
        self,
        db: Session,
        *,
        project_id: uuid.UUID,
        readable_document_ids: Sequence[uuid.UUID],
        readable_ingested_file_ids: Sequence[uuid.UUID],
        query_embedding: Sequence[float],
        k: int,
    ) -> list[ScoredChunk]:
        pass

    def delete_source(self, db: Session, *, source: ChunkSource) -> int:
        pass


_ITERATIVE_SCAN_MODES = frozenset({"strict_order", "relaxed_order", "off"})


def _apply_iterative_scan(db: Session) -> None:
    mode = (settings.RAG_HNSW_ITERATIVE_SCAN or "").strip().lower()
    if not mode:
        return
    if mode not in _ITERATIVE_SCAN_MODES:
        logger.warning(
            "ignoring RAG_HNSW_ITERATIVE_SCAN=%r; expected one of %s",
            mode, ", ".join(sorted(_ITERATIVE_SCAN_MODES)),
        )
        return
    db.execute(text(f"SET LOCAL hnsw.iterative_scan = {mode}"))


class PgVectorStore:
    def add_chunks(
        self,
        db: Session,
        *,
        source: ChunkSource,
        project_id: uuid.UUID,
        chunks: Sequence[PreparedChunk],
        embedding_model: str,
        embedding_dim: int,
    ) -> int:
        expected = settings.RAG_EMBEDDING_DIMENSIONS
        if chunks and embedding_dim != expected:
            raise VectorDimensionMismatch(
                f"{embedding_model!r} produced {embedding_dim}-dimensional vectors, "
                f"but the embedding column holds {expected}. Changing the embedding "
                f"model to a different width requires a schema migration."
            )

        self.delete_source(db, source=source)
        for chunk in chunks:
            db.add(
                DocumentChunk(
                    document_id=source.document_id,
                    ingested_file_id=source.ingested_file_id,
                    project_id=project_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=list(chunk.embedding),
                    embedding_model=embedding_model,
                    embedding_dim=embedding_dim,
                )
            )
        db.flush()
        return len(chunks)

    def search(
        self,
        db: Session,
        *,
        project_id: uuid.UUID,
        readable_document_ids: Sequence[uuid.UUID],
        readable_ingested_file_ids: Sequence[uuid.UUID],
        query_embedding: Sequence[float],
        k: int,
    ) -> list[ScoredChunk]:
        documents = list(readable_document_ids)
        files = list(readable_ingested_file_ids)

        if k <= 0 or (not documents and not files):
            return []

        expected = settings.RAG_EMBEDDING_DIMENSIONS
        if len(query_embedding) != expected:
            logger.warning(
                "refusing a %s-dimensional query against a %s-dimensional index",
                len(query_embedding), expected,
            )
            return []

        source_filters = []
        if documents:
            source_filters.append(DocumentChunk.document_id.in_(documents))
        if files:
            source_filters.append(DocumentChunk.ingested_file_id.in_(files))

        _apply_iterative_scan(db)

        distance = DocumentChunk.embedding.cosine_distance(list(query_embedding))
        rows = db.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.ingested_file_id,
                DocumentChunk.page_number,
                DocumentChunk.chunk_index,
                DocumentChunk.content,
                distance.label("distance"),
            )
            .where(
                DocumentChunk.project_id == project_id,
                or_(*source_filters),
            )
            .order_by(distance)
            .limit(k)
        ).all()

        return [
            ScoredChunk(
                chunk_id=row.id,
                source=ChunkSource(
                    document_id=row.document_id,
                    ingested_file_id=row.ingested_file_id,
                ),
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                content=row.content,
                score=float(1.0 - row.distance),
            )
            for row in rows
        ]

    def delete_source(self, db: Session, *, source: ChunkSource) -> int:
        result = db.execute(delete(DocumentChunk).where(source.column == source.id))
        return int(result.rowcount or 0)


_default_store: VectorStore = PgVectorStore()


def get_vector_store() -> VectorStore:
    return _default_store
