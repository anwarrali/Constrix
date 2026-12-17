from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, oauth2_scheme, user_has_project_access
from app.db.database import get_db
from app.models.user import User
from app.services import mcp
from app.services.ai_tools.contracts import ToolKind
from app.services.ai_tools.registry import BY_NAME
from app.services.audit_service import record_audit
from app.services.mcp import credentials, limits
from app.services.mcp.credentials import Credential, CredentialError
from app.services.mcp.protocol import (
    INTERNAL_ERROR, INVALID_REQUEST, PARSE_ERROR, ProtocolError,
)

logger = logging.getLogger("uvicorn.error").getChild("mcp.api")

router = APIRouter(prefix="/mcp", tags=["MCP"])

PROTOCOL_HEADER = "MCP-Protocol-Version"

MAX_BODY_BYTES = 256 * 1024


def require_mcp_enabled() -> None:
    if not settings.MCP_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The MCP tool surface is not enabled on this server",
        )


def mcp_credential(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Credential:
    if credentials.looks_like_client_token(token):
        try:
            return credentials.from_client_token(db, token)
        except CredentialError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail=error.detail,
                headers={"WWW-Authenticate": "Bearer"} if error.status_code == 401 else None,
            ) from error
    return credentials.session_credential(
        get_current_user(request=request, token=token, db=db)
    )


@router.get("/projects/{project_id}")
def mcp_stream_not_supported(project_id: uuid.UUID):
    require_mcp_enabled()
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail=(
            "This MCP server does not offer a server-to-client stream. "
            "Send JSON-RPC requests by POST to the same URL."
        ),
    )


@router.post("/projects/{project_id}")
async def mcp_endpoint(
    project_id: uuid.UUID,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    credential: Credential = Depends(mcp_credential),
):
    require_mcp_enabled()
    current_user = credential.user

    if not credential.allows_project(project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This MCP client token is issued for a different project",
        )

    if not user_has_project_access(db, current_user, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project",
        )

    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The request body is too large for a tool call",
        )

    response.headers[PROTOCOL_HEADER] = _negotiated_version(request)

    try:
        message = _decode(raw)
    except ProtocolError as error:
        return mcp.error_response(None, error.code, error.message)

    budget = _charge(db, credential, message)
    response.headers.update(budget.headers)

    if isinstance(message, list):
        if not message:
            return mcp.error_response(None, INVALID_REQUEST, "An empty batch is not a request")
        replies = [
            reply for item in message
            if (reply := _dispatch(db, credential, project_id, item)) is not None
        ]
        if not replies:
            return _accepted(response)
        return replies

    reply = _dispatch(db, credential, project_id, message)
    if reply is None:
        return _accepted(response)
    return reply


def _accepted(response: Response) -> Response:
    return Response(status_code=status.HTTP_202_ACCEPTED,
                    headers=dict(response.headers))


def _decode(raw: bytes):
    import json

    if not raw.strip():
        raise ProtocolError(INVALID_REQUEST, "The request body is empty")
    try:
        return json.loads(raw)
    except ValueError as error:
        raise ProtocolError(PARSE_ERROR, f"The body is not valid JSON: {error}") from error


def _negotiated_version(request: Request) -> str:
    requested = request.headers.get(PROTOCOL_HEADER, "")
    if requested in mcp.SUPPORTED_PROTOCOL_VERSIONS:
        return requested
    return mcp.PROTOCOL_VERSION


def _charge(db: Session, credential: Credential, message):
    units = limits.cost(message)
    if units == 0:
        return limits.unlimited()

    if limits.is_enabled() and units > settings.MCP_RATE_LIMIT_CALLS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"A batch may contain at most {settings.MCP_RATE_LIMIT_CALLS} "
                "tool calls"
            ),
        )

    budget = limits.consume(db, key=credential.rate_key, units=units)
    db.commit()

    if not budget.allowed:
        logger.warning(
            "[MCP] rate limited actor=%s via=%s units=%s retry_after=%ss",
            credential.user.id, credential.label, units, budget.retry_after,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many tool calls. Slow down and try again shortly.",
            headers=budget.headers,
        )
    return budget


def _dispatch(db: Session, credential: Credential, project_id, message) -> dict | None:
    if not isinstance(message, dict):
        return mcp.error_response(None, INVALID_REQUEST, "A request must be an object")

    user = credential.user
    request_id = message.get("id")
    try:
        reply = mcp.handle(db, user=user, project_id=project_id, message=message,
                           credential=credential)
    except ProtocolError as error:
        return mcp.error_response(request_id, error.code, error.message, error.data)
    except Exception:
        logger.exception("[MCP] dispatch failed for method %r", message.get("method"))
        return mcp.error_response(request_id, INTERNAL_ERROR, "The request could not be completed")

    _audit(db, user, project_id, message, reply)
    return reply


def _audit(db: Session, user: User, project_id, message, reply) -> None:
    if message.get("method") != "tools/call" or reply is None:
        return
    name = (message.get("params") or {}).get("name")
    tool = BY_NAME.get(name) if isinstance(name, str) else None
    if tool is None or tool.kind is not ToolKind.PROPOSE:
        return

    result = reply.get("result") or {}
    record_audit(
        db, actor_id=user.id, action="mcp_tool_proposed", entity_type="project",
        entity_id=project_id, project_id=project_id,
        details={"tool": name, "ok": not result.get("isError", False)},
    )
    db.commit()
