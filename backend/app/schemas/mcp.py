from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import Field

from app.schemas.user import CamelModel


class McpTokenCreate(CamelModel):
    name: str = Field(min_length=1, max_length=120)
    project_id: UUID
    scopes: Optional[List[str]] = None
    lifetime_days: Optional[int] = Field(default=None, ge=1, le=3650)


class McpTokenOut(CamelModel):
    id: UUID
    name: str
    project_id: UUID
    prefix: str
    scopes: List[str]
    created_at: datetime
    expires_at: datetime
    last_used_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    active: bool = True
    owner_id: UUID
    owner_name: Optional[str] = None


class McpTokenCreated(CamelModel):
    token: str
    record: McpTokenOut
    warning: str = (
        "This is the only time the token is shown. Store it in the MCP "
        "client's configuration now; the server keeps only a hash and cannot "
        "show it again."
    )
