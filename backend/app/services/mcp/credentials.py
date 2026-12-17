from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.security import hash_token
from app.models.enums import UserStatus
from app.models.mcp_token import (
    ALL_SCOPES, SCOPE_PROPOSE, SCOPE_READ, TOKEN_PREFIX, McpClientToken,
)
from app.models.user import User

TOUCH_INTERVAL_SECONDS = 60


class CredentialError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class Credential:
    user: User
    scopes: frozenset[str]
    kind: str
    project_id: uuid.UUID | None = None
    token_id: uuid.UUID | None = None
    label: str = "session"

    @property
    def rate_key(self) -> str:
        if self.token_id is not None:
            return f"token:{self.token_id}"
        return f"user:{self.user.id}"

    def allows_project(self, project_id) -> bool:
        if self.project_id is None:
            return True
        return str(self.project_id) == str(project_id)

    def allows_proposals(self) -> bool:
        return SCOPE_PROPOSE in self.scopes

    def allows_definition(self, definition: dict) -> bool:
        if SCOPE_READ not in self.scopes:
            return False
        if definition.get("requiresConfirmation") or definition.get("kind") == "PROPOSE":
            return self.allows_proposals()
        return True


def session_credential(user: User) -> Credential:
    return Credential(user=user, scopes=frozenset(ALL_SCOPES), kind="session")


def looks_like_client_token(raw: str) -> bool:
    return bool(raw) and raw.startswith(TOKEN_PREFIX)


def from_client_token(db: Session, raw: str, *, now: datetime | None = None) -> Credential:
    now = now or datetime.now(timezone.utc)
    row = db.query(McpClientToken).filter(
        McpClientToken.token_hash == hash_token(raw),
    ).first()

    if row is None:
        raise CredentialError(401, "This MCP client token is not recognised")
    if row.revoked_at is not None:
        raise CredentialError(401, "This MCP client token has been revoked")
    if row.is_expired(now):
        raise CredentialError(401, "This MCP client token has expired")

    user = row.user or db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        raise CredentialError(401, "This MCP client token is not recognised")
    if user.status in {UserStatus.INACTIVE, UserStatus.SUSPENDED}:
        raise CredentialError(403, "User account is deactivated or suspended")
    if user.must_change_password:
        raise CredentialError(403, "PASSWORD_CHANGE_REQUIRED")

    _touch(db, row, now)

    return Credential(
        user=user,
        scopes=frozenset(row.scope_set & set(ALL_SCOPES)),
        kind="token",
        project_id=row.project_id,
        token_id=row.id,
        label=row.prefix,
    )


def _touch(db: Session, row: McpClientToken, now: datetime) -> None:
    last = row.last_used_at
    if last is not None:
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if now - last < timedelta(seconds=TOUCH_INTERVAL_SECONDS):
            return
    row.last_used_at = now
    db.commit()
