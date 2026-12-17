from __future__ import annotations

import asyncio
import logging
import time
import uuid

from app.core.deps import accessible_project_ids
from app.core.config import settings
from app.db.database import SessionLocal
from app.models.enums import UserStatus
from app.models.user import User
from app.services.realtime.publisher import RealtimeEvent

logger = logging.getLogger("uvicorn.error").getChild("realtime.broker")


class AuthorizationScope:
    def __init__(self, user_id: uuid.UUID):
        self.user_id = user_id
        self.project_ids: list[uuid.UUID] | None = []
        self.is_active: bool = False
        self.refreshed_at: float = 0.0

    @property
    def unrestricted(self) -> bool:
        return self.project_ids is None

    def allows(self, event: RealtimeEvent) -> bool:
        if not self.is_active:
            return False
        if event.user_id is not None:
            return event.user_id == self.user_id
        if event.project_id is not None:
            return self.unrestricted or event.project_id in (self.project_ids or [])
        return False

    def refresh(self) -> None:
        session = SessionLocal()
        try:
            user = session.query(User).filter(User.id == self.user_id).first()
            if user is None or user.status in {UserStatus.INACTIVE, UserStatus.SUSPENDED}:
                self.is_active = False
                self.project_ids = []
            else:
                self.is_active = True
                self.project_ids = accessible_project_ids(session, user)
        except Exception:
            logger.exception("could not refresh realtime authorization; failing closed")
            self.is_active = False
            self.project_ids = []
        finally:
            session.close()
            self.refreshed_at = time.monotonic()

    def refresh_if_stale(self) -> None:
        if time.monotonic() - self.refreshed_at >= settings.REALTIME_AUTH_TTL_SECONDS:
            self.refresh()


class Subscriber:
    def __init__(self, user_id: uuid.UUID, event_types: set[str] | None = None):
        self.scope = AuthorizationScope(user_id)
        self.event_types = event_types or None
        self.queue: asyncio.Queue[RealtimeEvent] = asyncio.Queue(
            maxsize=settings.REALTIME_MAX_QUEUE
        )
        self.dropped = 0

    def accepts(self, event: RealtimeEvent) -> bool:
        self.scope.refresh_if_stale()
        if not self.scope.allows(event):
            return False
        if self.event_types is not None and event.type not in self.event_types:
            return False
        return True

    def offer(self, event: RealtimeEvent) -> None:
        if not self.accepts(event):
            return
        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull:
            self.dropped += 1
            if self.dropped == 1 or self.dropped % 50 == 0:
                logger.warning(
                    "realtime subscriber %s is not keeping up (%s dropped)",
                    self.scope.user_id, self.dropped,
                )


class RealtimeBroker:
    def __init__(self) -> None:
        self._subscribers: set[Subscriber] = set()

    def add(self, subscriber: Subscriber) -> None:
        self._subscribers.add(subscriber)
        logger.info(
            "realtime connection opened (user=%s, connections=%s)",
            subscriber.scope.user_id, len(self._subscribers),
        )

    def remove(self, subscriber: Subscriber) -> None:
        self._subscribers.discard(subscriber)
        logger.info(
            "realtime connection closed (user=%s, connections=%s, dropped=%s)",
            subscriber.scope.user_id, len(self._subscribers), subscriber.dropped,
        )

    @property
    def connection_count(self) -> int:
        return len(self._subscribers)

    def dispatch(self, event: RealtimeEvent) -> None:
        delivered = 0
        for subscriber in list(self._subscribers):
            before = subscriber.queue.qsize()
            subscriber.offer(event)
            if subscriber.queue.qsize() > before:
                delivered += 1
        logger.debug(
            "event %s (%s) offered to %s connection(s), delivered to %s",
            event.type, event.id, len(self._subscribers), delivered,
        )


_broker = RealtimeBroker()


def get_broker() -> RealtimeBroker:
    return _broker
