from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_token
from app.models.mcp_token import (
    ALL_SCOPES, SCOPE_READ, TOKEN_PREFIX, McpClientToken,
)
from app.models.user import User

PREFIX_LENGTH = len(TOKEN_PREFIX) + 8


class TokenError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def normalise_scopes(requested) -> str:
    if requested is None:
        return SCOPE_READ
    if isinstance(requested, str):
        requested = requested.split()
    unknown = [item for item in requested if item not in ALL_SCOPES]
    if unknown:
        raise TokenError(400, f"Unknown scope: {', '.join(sorted(unknown))}")
    granted = set(requested) | {SCOPE_READ}
    return " ".join(scope for scope in ALL_SCOPES if scope in granted)


def _expiry(lifetime_days: int | None, now: datetime) -> datetime:
    days = settings.MCP_TOKEN_DEFAULT_LIFETIME_DAYS if lifetime_days is None else lifetime_days
    if days < 1:
        raise TokenError(400, "A token must be valid for at least one day")
    if days > settings.MCP_TOKEN_MAX_LIFETIME_DAYS:
        raise TokenError(
            400,
            f"A token may not be valid for more than "
            f"{settings.MCP_TOKEN_MAX_LIFETIME_DAYS} days",
        )
    return now + timedelta(days=days)


def live_tokens(db: Session, *, user_id: uuid.UUID, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    return db.query(McpClientToken).filter(
        McpClientToken.user_id == user_id,
        McpClientToken.revoked_at.is_(None),
        McpClientToken.expires_at > now,
    )


def issue(
    db: Session,
    *,
    owner: User,
    project_id: uuid.UUID,
    name: str,
    scopes=None,
    lifetime_days: int | None = None,
    now: datetime | None = None,
) -> tuple[McpClientToken, str]:
    now = now or datetime.now(timezone.utc)

    label = (name or "").strip()
    if not label:
        raise TokenError(400, "A token needs a name, so it can be recognised later")
    if len(label) > 120:
        raise TokenError(400, "That name is too long")

    granted = normalise_scopes(scopes)
    expires_at = _expiry(lifetime_days, now)

    if live_tokens(db, user_id=owner.id, now=now).count() >= settings.MCP_TOKENS_PER_USER_MAX:
        raise TokenError(
            409,
            f"You already hold {settings.MCP_TOKENS_PER_USER_MAX} live MCP tokens. "
            "Revoke one before issuing another.",
        )

    secret = f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    row = McpClientToken(
        user_id=owner.id,
        project_id=project_id,
        name=label,
        token_hash=hash_token(secret),
        prefix=secret[:PREFIX_LENGTH],
        scopes=granted,
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    return row, secret


def visible_tokens(db: Session, *, viewer: User, include_revoked: bool = False,
                   now: datetime | None = None):
    from app.services.authorization import has_permission

    now = now or datetime.now(timezone.utc)
    query = db.query(McpClientToken)
    if not has_permission(db, viewer, "platform.manage_users"):
        query = query.filter(McpClientToken.user_id == viewer.id)
    if not include_revoked:
        query = query.filter(
            McpClientToken.revoked_at.is_(None),
            McpClientToken.expires_at > now,
        )
    return query.order_by(McpClientToken.created_at.desc())


def revoke(db: Session, row: McpClientToken, *, now: datetime | None = None) -> bool:
    if row.revoked_at is not None:
        return False
    row.revoked_at = now or datetime.now(timezone.utc)
    return True


def find_for_revocation(db: Session, *, viewer: User, token_id: uuid.UUID):
    from app.services.authorization import has_permission

    query = db.query(McpClientToken).filter(McpClientToken.id == token_id)
    if not has_permission(db, viewer, "platform.manage_users"):
        query = query.filter(McpClientToken.user_id == viewer.id)
    return query.first()


__all__ = [
    "PREFIX_LENGTH", "TokenError", "find_for_revocation", "issue",
    "live_tokens", "normalise_scopes", "revoke", "visible_tokens",
]
