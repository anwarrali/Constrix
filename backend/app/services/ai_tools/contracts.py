from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel


class ToolKind(str, Enum):
    READ = "READ"
    PROPOSE = "PROPOSE"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    kind: ToolKind
    description: str
    arguments: type[BaseModel]
    permission_code: str | None
    handler: Callable[..., Any] = field(repr=False, default=None)
    project_scoped: bool = True
    authorization_note: str = ""

    @property
    def requires_confirmation(self) -> bool:
        return self.kind is ToolKind.PROPOSE

    def json_schema(self) -> dict:
        return self.arguments.model_json_schema()

    def as_definition(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind.value,
            "description": self.description,
            "parameters": self.json_schema(),
            "permission": self.permission_code,
            "projectScoped": self.project_scoped,
            "requiresConfirmation": self.requires_confirmation,
            "authorizationNote": self.authorization_note,
        }


class ToolError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class ToolResult:
    tool: str
    ok: bool
    data: dict = field(default_factory=dict)
    proposal: dict | None = None
    error_code: str | None = None
    error: str | None = None

    def as_json(self) -> dict:
        payload: dict[str, Any] = {"tool": self.tool, "ok": self.ok, "data": self.data}
        if self.proposal is not None:
            payload["proposal"] = self.proposal
            payload["requiresConfirmation"] = True
        if not self.ok:
            payload["errorCode"] = self.error_code
            payload["error"] = self.error
        return payload
