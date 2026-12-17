from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.schemas.user import CamelModel


class IngestedFileOut(CamelModel):
    id: UUID
    project_id: UUID
    uploaded_by_id: UUID
    parent_file_id: UUID | None = None

    original_filename: str
    content_type: str | None = None
    detected_format: str | None = None
    file_category: str
    document_kind: str | None = None
    file_size_bytes: int

    status: str
    progress: int
    processor_name: str | None = None
    error: dict | None = None

    classification_json: dict = {}
    metadata_json: dict = {}

    checksum_sha256: str | None = None
    duplicate_of_id: UUID | None = None
    source_entity_type: str | None = None
    source_entity_id: UUID | None = None

    processing_started_at: datetime | None = None
    processing_completed_at: datetime | None = None

    index_status: str = "NOT_INDEXED"
    indexed_at: datetime | None = None
    index_error: str | None = None
    created_at: datetime
    updated_at: datetime


class IngestedFilePage(CamelModel):
    items: list[IngestedFileOut]
    total: int
    limit: int
    offset: int


class UploadConstraints(CamelModel):
    max_file_bytes: int
    max_file_mb: int
    accepted_extensions: list[str]
    max_package_entries: int
    max_package_total_bytes: int
    max_package_depth: int
    categories: list[str]


class IngestionRetryOut(CamelModel):
    file: IngestedFileOut
    queued: bool = Field(
        description="True when the file was handed to the background pool; "
                    "false when it was processed inline.",
    )
