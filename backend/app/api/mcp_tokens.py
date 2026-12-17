from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.mcp import require_mcp_enabled
from app.core.deps import get_current_user, user_has_project_access
from app.db.database import get_db
from app.models.mcp_token import McpClientToken
from app.models.user import User
from app.schemas.mcp import McpTokenCreate, McpTokenCreated, McpTokenOut
from app.services.audit_service import record_audit
from app.services.mcp import tokens as token_service
from app.services.mcp.tokens import TokenError

router = APIRouter(prefix="/mcp/tokens", tags=["MCP"])


def _out(row: McpClientToken, now: datetime | None = None) -> McpTokenOut:
    owner = row.user
    return McpTokenOut(
        id=row.id,
        name=row.name,
        project_id=row.project_id,
        prefix=row.prefix,
        scopes=sorted(row.scope_set),
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        active=row.is_usable(now or datetime.now(timezone.utc)),
        owner_id=row.user_id,
        owner_name=getattr(owner, "full_name", None),
    )


@router.post("", response_model=McpTokenCreated, status_code=status.HTTP_201_CREATED)
def create_token(
    payload: McpTokenCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_mcp_enabled()

    if not user_has_project_access(db, current_user, payload.project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project",
        )

    try:
        row, secret = token_service.issue(
            db,
            owner=current_user,
            project_id=payload.project_id,
            name=payload.name,
            scopes=payload.scopes,
            lifetime_days=payload.lifetime_days,
        )
    except TokenError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error

    record_audit(
        db, actor_id=current_user.id, action="mcp_token_created",
        entity_type="mcp_client_token", entity_id=row.id,
        project_id=payload.project_id,
        details={"prefix": row.prefix, "scopes": row.scopes,
                 "expiresAt": row.expires_at.isoformat()},
    )
    db.commit()
    db.refresh(row)

    return McpTokenCreated(token=secret, record=_out(row))


@router.get("", response_model=list[McpTokenOut])
def list_tokens(
    include_revoked: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_mcp_enabled()
    now = datetime.now(timezone.utc)
    rows = token_service.visible_tokens(
        db, viewer=current_user, include_revoked=include_revoked, now=now,
    ).all()
    return [_out(row, now) for row in rows]


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(
    token_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = token_service.find_for_revocation(db, viewer=current_user, token_id=token_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

    if token_service.revoke(db, row):
        record_audit(
            db, actor_id=current_user.id, action="mcp_token_revoked",
            entity_type="mcp_client_token", entity_id=row.id,
            project_id=row.project_id,
            details={"prefix": row.prefix, "ownerId": str(row.user_id)},
        )
        db.commit()
    return None
