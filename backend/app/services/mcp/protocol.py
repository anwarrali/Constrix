from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.models.user import User
from app.services import ai_tools
from app.services.ai_tools.contracts import ToolKind, ToolResult
from app.services.ai_tools.registry import BY_NAME

logger = logging.getLogger("uvicorn.error").getChild("mcp")

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = (PROTOCOL_VERSION, "2025-03-26", "2024-11-05")

SERVER_NAME = "construction-platform"
SERVER_TITLE = "Constrix"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class ProtocolError(Exception):
    def __init__(self, code: int, message: str, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def _result(request_id: Any, payload: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def error_response(request_id: Any, code: int, message: str,
                   data: dict | None = None) -> dict:
    body: dict[str, Any] = {"code": code, "message": message}
    if data:
        body["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": body}


def _annotations(definition: dict) -> dict:
    proposes = definition["kind"] == ToolKind.PROPOSE.value
    return {
        "title": definition["name"].replace("_", " ").title(),
        "readOnlyHint": not proposes,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


def _describe(definition: dict) -> str:
    parts = [definition["description"]]
    if definition["requiresConfirmation"]:
        parts.append(
            "PROPOSAL ONLY: this does not perform the change. It returns a "
            "proposal that a person must confirm, after which the platform "
            "re-checks permission and executes it. Never report the result of "
            "this tool as something that has happened."
        )
    if definition.get("permission"):
        parts.append(f"Requires the {definition['permission']} permission.")
    return " ".join(parts)


def tool_descriptor(definition: dict) -> dict:
    return {
        "name": definition["name"],
        "title": definition["name"].replace("_", " ").title(),
        "description": _describe(definition),
        "inputSchema": definition["parameters"],
        "annotations": _annotations(definition),
    }


def _content_blocks(payload: dict) -> list[dict]:
    return [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, default=str)}]


def _initialize(params: dict) -> dict:
    requested = str(params.get("protocolVersion") or "")
    version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
    client = params.get("clientInfo") or {}
    if client:
        logger.info(
            "[MCP] initialize from %s %s (protocol %s)",
            client.get("name", "?"), client.get("version", "?"), requested or "unspecified",
        )
    return {
        "protocolVersion": version,
        "capabilities": {
            "tools": {"listChanged": False},
        },
        "serverInfo": {
            "name": SERVER_NAME,
            "title": SERVER_TITLE,
            "version": _server_version(),
        },
        "instructions": (
            "Tools for one construction project. Everything listed is already "
            "scoped to what this caller may see: a tool you cannot use is not "
            "listed, and calling it anyway is refused. Tools whose description "
            "begins PROPOSAL ONLY change nothing — they return a proposal for a "
            "person to confirm."
        ),
    }


def _server_version() -> str:
    from app.main import app

    return getattr(app, "version", "1.0.0")


def _tools_list(db: Session, user: User, project_id, credential=None) -> dict:
    definitions = ai_tools.available_tools(db, user=user, project_id=project_id)
    if credential is not None:
        definitions = [item for item in definitions if credential.allows_definition(item)]
    return {"tools": [tool_descriptor(item) for item in definitions]}


def _scope_refusal(name: str, credential) -> ToolResult | None:
    if credential is None:
        return None
    tool = BY_NAME.get(name)
    if tool is None or credential.allows_definition(tool.as_definition()):
        return None
    return ToolResult(
        name, ok=False, error_code="SCOPE_DENIED",
        error=(
            "This credential is not scoped for that tool. An MCP client token "
            "needs the mcp:propose scope to reach a tool that proposes changes."
        ),
    )


def _tools_call(db: Session, user: User, project_id, params: dict,
                credential=None) -> dict:
    name = params.get("name")
    if not isinstance(name, str) or not name:
        raise ProtocolError(INVALID_PARAMS, "A tool name is required")

    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ProtocolError(INVALID_PARAMS, "Tool arguments must be an object")

    result = _scope_refusal(name, credential) or ai_tools.call_tool(
        db, user=user, project_id=project_id, name=name, arguments=arguments,
    )
    payload = result.as_json()

    logger.info(
        "[MCP] tools/call project=%s actor=%s via=%s tool=%s ok=%s code=%s",
        project_id, user.id, getattr(credential, "label", "session"),
        name, result.ok, result.error_code or "-",
    )

    return {
        "content": _content_blocks(payload),
        "structuredContent": payload,
        "isError": not result.ok,
    }


UNSCOPED_METHODS = frozenset({"initialize", "ping"})

NOTIFICATION_PREFIX = "notifications/"


def handle(db: Session, *, user: User, project_id, message: dict,
           credential=None) -> dict | None:
    if message.get("jsonrpc") != "2.0":
        raise ProtocolError(INVALID_REQUEST, "Only JSON-RPC 2.0 is supported")

    method = message.get("method")
    if not isinstance(method, str) or not method:
        raise ProtocolError(INVALID_REQUEST, "A method is required")

    params = message.get("params") or {}
    if not isinstance(params, dict):
        raise ProtocolError(INVALID_PARAMS, "Params must be an object")

    request_id = message.get("id")
    is_notification = "id" not in message or method.startswith(NOTIFICATION_PREFIX)

    if method == "initialize":
        payload = _initialize(params)
    elif method == "ping":
        payload = {}
    elif method == "tools/list":
        payload = _tools_list(db, user, project_id, credential)
    elif method == "tools/call":
        payload = _tools_call(db, user, project_id, params, credential)
    elif method.startswith(NOTIFICATION_PREFIX):
        logger.debug("[MCP] notification %s", method)
        return None
    else:
        raise ProtocolError(METHOD_NOT_FOUND, f"Unknown method {method!r}")

    if is_notification:
        return None
    return _result(request_id, payload)


def known_tool_names() -> set[str]:
    return set(BY_NAME)
