from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.user import User
from app.services.ai_tools import ToolResult, call_tool


class ToolReadFailure(RuntimeError):
    pass


@dataclass
class AgentContext:
    db: Session
    user: User
    project_id: object
    agent: object
    calls: list[dict] = field(default_factory=list)

    def call(self, tool: str, arguments: dict | None = None) -> ToolResult:
        if tool not in self.agent.allowed_tools:
            result = ToolResult(
                tool, ok=False, error_code="TOOL_NOT_GRANTED",
                error=f"{self.agent.name} may not call {tool!r}",
            )
        else:
            result = call_tool(
                self.db, user=self.user, project_id=self.project_id,
                name=tool, arguments=arguments or {},
            )
        coverage = {}
        if result.ok and isinstance(result.data, dict):
            lists = [v for v in result.data.values() if isinstance(v, list)]
            if lists:
                count = len(lists[0])
                total = result.data.get("total")
                coverage = {"returned": count, "total": total,
                            "complete": total <= count if isinstance(total, int)
                            else count < (arguments or {}).get("limit", count + 1)}
        self.calls.append({
            "tool": tool, "ok": result.ok,
            "errorCode": result.error_code, "arguments": arguments or {},
            "coverage": coverage,
        })
        return result

    def data(self, tool: str, arguments: dict | None = None) -> dict:
        result = self.call(tool, arguments)
        if not result.ok and result.error_code in {"TOOL_FAILED", "INVALID_ARGUMENTS", "TOOL_NOT_GRANTED"}:
            raise ToolReadFailure(f"{tool}: {result.error_code}")
        return result.data if result.ok else {}

    @property
    def refused_tools(self) -> list[str]:
        return [item["tool"] for item in self.calls if not item["ok"]]
