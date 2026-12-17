from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services import rate_limit_service

SCOPE = "mcp_tool_call"

PRUNE_OLDER_THAN_SECONDS = 86_400


@dataclass(frozen=True)
class Budget:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int = 0
    enabled: bool = True

    @property
    def headers(self) -> dict[str, str]:
        if not self.enabled:
            return {}
        values = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(max(0, self.remaining)),
        }
        if not self.allowed:
            values["Retry-After"] = str(self.retry_after)
        return values


def unlimited() -> Budget:
    return Budget(allowed=True, limit=0, remaining=0, enabled=False)


def is_enabled() -> bool:
    return settings.MCP_RATE_LIMIT_CALLS > 0 and settings.MCP_RATE_LIMIT_WINDOW_SECONDS > 0


def cost(message) -> int:
    if isinstance(message, list):
        return sum(cost(item) for item in message)
    if isinstance(message, dict) and message.get("method") == "tools/call":
        return 1
    return 0


def consume(db: Session, *, key: str, units: int, now: datetime | None = None) -> Budget:
    if not is_enabled() or units <= 0:
        return unlimited()

    now = now or datetime.now(timezone.utc)
    limit = settings.MCP_RATE_LIMIT_CALLS
    window = settings.MCP_RATE_LIMIT_WINDOW_SECONDS

    used = rate_limit_service.count_recent(
        db, scope=SCOPE, key=key, window_seconds=window, now=now,
    )
    if used == 0:
        _prune_if_idle(db, now)

    if used + units > limit:
        wait = rate_limit_service.seconds_until_slot_frees(
            db, scope=SCOPE, key=key, window_seconds=window, limit=limit, now=now,
        )
        return Budget(
            allowed=False, limit=limit, remaining=max(0, limit - used),
            retry_after=max(1, math.ceil(wait)),
        )

    for _ in range(units):
        rate_limit_service.record_hit(db, scope=SCOPE, key=key, now=now)

    return Budget(allowed=True, limit=limit, remaining=max(0, limit - used - units))


def _prune_if_idle(db: Session, now: datetime) -> None:
    rate_limit_service.prune(db, older_than_seconds=PRUNE_OLDER_THAN_SECONDS, now=now)
