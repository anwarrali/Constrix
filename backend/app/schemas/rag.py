from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import Field

from app.schemas.user import CamelModel


class DocumentIndexStatus(CamelModel):
    document_id: UUID
    status: str
    page_count: Optional[int] = None
    chunk_count: int = 0
    indexed_at: Optional[datetime] = None
    error: Optional[str] = None


class IngestedFileIndexStatus(CamelModel):
    file_id: UUID
    status: str
    extraction: Optional[str] = None
    indexable: bool = False
    not_indexable_reason: Optional[str] = None
    chunk_count: int = 0
    indexed_at: Optional[datetime] = None
    error: Optional[str] = None


class RagReindexRequest(CamelModel):
    scope: str = Field(default="STALE", pattern="^(STALE|FAILED|ALL)$")


class RagReindexStatus(CamelModel):
    job_id: Optional[UUID] = None
    project_id: UUID
    status: Optional[str] = None
    scope: Optional[str] = None
    attempt: int = 0

    total_sources: int = 0
    processed_sources: int = 0
    succeeded_sources: int = 0
    failed_sources: int = 0
    skipped_sources: int = 0
    chunk_count: int = 0

    embedding_model: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    failure_code: Optional[str] = None

    embedding_summary: dict = {}


class RagQueryRequest(CamelModel):
    project_id: UUID
    query: str = Field(min_length=3, max_length=2000)
    document_id: Optional[UUID] = None


class RagCitation(CamelModel):
    source_type: str
    document_id: Optional[UUID] = None
    ingested_file_id: Optional[UUID] = None
    title: str
    page: int
    snippet: str
    sheet: Optional[str] = None
    cell_range: Optional[str] = None


class RagQueryResponse(CamelModel):
    outcome: str = "INSUFFICIENT_EVIDENCE"
    verified: bool = False
    answer: str
    found: bool
    citations: list[RagCitation]
    chunks_used: int
    route: str = "DOCUMENTS"
    route_reason: Optional[str] = None
    route_matched: Optional[str] = None


class FileSearchRequest(CamelModel):
    project_id: UUID
    query: str = Field(min_length=2, max_length=500)


class FileSearchSnippet(CamelModel):
    page: int
    snippet: str


class FileSearchHit(CamelModel):
    source_type: str
    document_id: Optional[UUID] = None
    ingested_file_id: Optional[UUID] = None
    title: str
    format: Optional[str] = None
    document_type: Optional[str] = None
    score: float
    matched_terms: list[str] = []
    title_match: bool = False
    semantic: bool = False
    snippets: list[FileSearchSnippet] = []


class FileSearchResponse(CamelModel):
    query: str
    semantic: bool
    results: list[FileSearchHit]
    took_ms: int
