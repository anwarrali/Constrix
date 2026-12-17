from __future__ import annotations

import logging

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.deps import user_has_project_access
from app.models.user import User
from app.models.enums import UserStatus
from app.services.ai_tools.contracts import ToolError, ToolResult
from app.services.ai_tools.registry import BY_NAME
from app.services.authorization import has_permission

logger = logging.getLogger(__name__)


def available_tools(db: Session, *, user: User, project_id) -> list[dict]:
    if not user_has_project_access(db, user, project_id):
        return []
    return [
        tool.as_definition()
        for tool in BY_NAME.values()
        if _permitted(db, user, project_id, tool)
    ]


def _permitted(db: Session, user: User, project_id, tool) -> bool:
    if tool.permission_code is None:
        return True
    return has_permission(db, user, tool.permission_code, project_id)


def call_tool(
    db: Session,
    *,
    user: User,
    project_id,
    name: str,
    arguments: dict | None = None,
) -> ToolResult:
    tool = BY_NAME.get(name)
    if tool is None:
        return ToolResult(name, ok=False, error_code="UNKNOWN_TOOL",
                          error=f"No tool named {name!r}")

    if user.status != UserStatus.ACTIVE:
        return ToolResult(name, ok=False, error_code="FORBIDDEN",
                          error="An active account is required")

    try:
        parsed = tool.arguments.model_validate(arguments or {})
    except ValidationError as error:
        return ToolResult(
            name, ok=False, error_code="INVALID_ARGUMENTS",
            error="; ".join(
                f"{'.'.join(str(part) for part in item['loc']) or 'arguments'}: {item['msg']}"
                for item in error.errors()[:5]
            ),
        )

    if tool.project_scoped:
        if project_id is None:
            return ToolResult(name, ok=False, error_code="INVALID_ARGUMENTS",
                              error="This tool requires a project")
        if not user_has_project_access(db, user, project_id):
            return ToolResult(name, ok=False, error_code="FORBIDDEN",
                              error="You do not have access to this project")
    if not _permitted(db, user, project_id, tool):
        return ToolResult(name, ok=False, error_code="FORBIDDEN",
                          error=f"The {tool.permission_code} permission is required")

    try:
        payload = tool.handler(db, user, project_id, parsed)
    except ToolError as error:
        return ToolResult(name, ok=False, error_code=error.code, error=error.message)
    except Exception:
        logger.exception("[AITools] %s failed", name)
        return ToolResult(name, ok=False, error_code="TOOL_FAILED",
                          error="The tool could not be completed")

    if tool.requires_confirmation:
        return ToolResult(name, ok=True, data={}, proposal=payload)
    return ToolResult(name, ok=True, data=payload)
