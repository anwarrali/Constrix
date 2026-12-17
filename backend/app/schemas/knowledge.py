from typing import Any, Optional
from uuid import UUID

from pydantic import Field

from app.schemas.user import CamelModel


class KnowledgeQueryRequest(CamelModel):
    query: str = Field(min_length=3, max_length=2000)
    language: Optional[str] = None


class KnowledgeCitation(CamelModel):
    source_type: str
    source_id: str
    title: str
    snippet: str
    page: Optional[int] = None
    evidence: dict[str, Any] = {}


class KnowledgeQueryResponse(CamelModel):
    outcome: str = "INSUFFICIENT_EVIDENCE"
    verified: bool = False
    answer: str
    found: bool
    citations: list[KnowledgeCitation]
    source: str
    route_reason: str
    route_matched: Optional[str] = None
    topic: Optional[str] = None
    data: dict[str, Any] = {}
