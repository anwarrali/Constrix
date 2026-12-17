from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings

logger = logging.getLogger("uvicorn.error").getChild("realtime.publish")

CHANNEL = "realtime"

MAX_PAYLOAD_BYTES = 7000


class EventType:
    NOTIFICATION_CREATED = "NOTIFICATION_CREATED"
    NOTIFICATION_UPDATED = "NOTIFICATION_UPDATED"
    MESSAGE_CREATED = "MESSAGE_CREATED"
    MESSAGE_UPDATED = "MESSAGE_UPDATED"
    TASK_CREATED = "TASK_CREATED"
    TASK_UPDATED = "TASK_UPDATED"
    ISSUE_CREATED = "ISSUE_CREATED"
    ISSUE_UPDATED = "ISSUE_UPDATED"
    REALTIME_RECONNECTED = "REALTIME_RECONNECTED"


ALL_EVENT_TYPES = frozenset(
    value
    for key, value in vars(EventType).items()
    if not key.startswith("_") and isinstance(value, str)
)


@dataclass(frozen=True)
class RealtimeEvent:
    type: str
    project_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"id": self.id, "type": self.type, "ts": self.ts}
        if self.project_id:
            payload["projectId"] = str(self.project_id)
        if self.user_id:
            payload["userId"] = str(self.user_id)
        if self.entity_type:
            payload["entityType"] = self.entity_type
        if self.entity_id:
            payload["entityId"] = str(self.entity_id)
        return payload

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "RealtimeEvent":
        def as_uuid(value):
            return uuid.UUID(value) if value else None

        return cls(
            id=payload.get("id") or uuid.uuid4().hex,
            type=payload["type"],
            ts=payload.get("ts") or datetime.now(timezone.utc).isoformat(),
            project_id=as_uuid(payload.get("projectId")),
            user_id=as_uuid(payload.get("userId")),
            entity_type=payload.get("entityType"),
            entity_id=as_uuid(payload.get("entityId")),
        )


def publish(db: Session, event: RealtimeEvent) -> bool:
    if not settings.REALTIME_ENABLED:
        return False
    if event.user_id is None and event.project_id is None:
        logger.warning("refusing to publish %s with neither userId nor projectId", event.type)
        return False

    payload = json.dumps(event.to_payload(), separators=(",", ":"))
    if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        logger.error("refusing to publish oversized %s event (%s bytes)", event.type, len(payload))
        return False

    try:
        db.execute(text("SELECT pg_notify(:channel, :payload)"), {"channel": CHANNEL, "payload": payload})
    except Exception:
        logger.exception("could not publish realtime event %s", event.type)
        return False

    logger.debug("published %s (%s)", event.type, event.id)
    return True


def publish_event(
    db: Session,
    *,
    event_type: str,
    project_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> bool:
    return publish(
        db,
        RealtimeEvent(
            type=event_type,
            project_id=project_id,
            user_id=user_id,
            entity_type=entity_type,
            entity_id=entity_id,
        ),
    )
