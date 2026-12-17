from __future__ import annotations

import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import SSE_TICKET_TYPE, create_sse_ticket, decode_token
from app.db.database import get_db
from app.models.enums import UserStatus
from app.models.user import User
from app.services.realtime import (
    ALL_EVENT_TYPES,
    RealtimeEvent,
    Subscriber,
    get_broker,
    get_listener,
)

from datetime import timedelta

logger = logging.getLogger("uvicorn.error").getChild("realtime.api")

router = APIRouter(prefix="/events", tags=["Realtime"])


def _require_enabled() -> None:
    if not settings.REALTIME_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Realtime updates are not enabled on this server",
        )


@router.post("/ticket")
def create_ticket(current_user: User = Depends(get_current_user)):
    _require_enabled()
    ticket = create_sse_ticket(
        str(current_user.id),
        timedelta(seconds=settings.REALTIME_TICKET_TTL_SECONDS),
    )
    return {
        "ticket": ticket,
        "expiresInSeconds": settings.REALTIME_TICKET_TTL_SECONDS,
        "heartbeatSeconds": settings.REALTIME_HEARTBEAT_SECONDS,
    }


def _user_from_ticket(ticket: str, db: Session) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired realtime ticket",
    )

    payload = decode_token(ticket)
    if payload is None or payload.get("type") != SSE_TICKET_TYPE:
        logger.info("realtime connection refused: invalid or wrong-purpose ticket")
        raise unauthorized

    subject = payload.get("sub")
    if not subject:
        raise unauthorized
    try:
        user_id = uuid.UUID(subject)
    except (ValueError, TypeError):
        raise unauthorized

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or user.status in {UserStatus.INACTIVE, UserStatus.SUSPENDED}:
        logger.info("realtime connection refused: user missing, inactive or suspended")
        raise unauthorized
    return user


@router.get("/stream")
async def stream_events(
    request: Request,
    ticket: str = Query(..., description="Short-lived ticket from POST /events/ticket"),
    types: str | None = Query(
        None,
        description=(
            "Optional comma-separated event types to narrow the stream. "
            "Can only reduce what is delivered, never widen it."
        ),
    ),
    db: Session = Depends(get_db),
):
    _require_enabled()
    user = _user_from_ticket(ticket, db)

    requested: set[str] | None = None
    if types:
        requested = {name.strip() for name in types.split(",") if name.strip()} & ALL_EVENT_TYPES
        if not requested:
            requested = None

    subscriber = Subscriber(user_id=user.id, event_types=requested)
    subscriber.scope.refresh()

    broker = get_broker()
    listener = get_listener()

    def on_event(event: RealtimeEvent) -> None:
        subscriber.offer(event)

    async def event_stream():
        broker.add(subscriber)
        listener.add_handler(on_event)
        try:
            yield f"retry: {settings.REALTIME_RETRY_MS}\n\n".encode()
            yield _frame("connected", {"userId": str(user.id), "ts": _now()})

            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(
                        subscriber.queue.get(),
                        timeout=settings.REALTIME_HEARTBEAT_SECONDS,
                    )
                except asyncio.TimeoutError:
                    yield b": ping\n\n"
                    continue
                yield _frame(event.type, event.to_payload(), event_id=event.id)
        except asyncio.CancelledError:  # pragma: no cover - normal disconnect
            raise
        finally:
            listener.remove_handler(on_event)
            broker.remove(subscriber)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/health")
def realtime_health(current_user: User = Depends(get_current_user)):
    listener = get_listener()
    return {
        "enabled": settings.REALTIME_ENABLED,
        "listenerConnected": listener.is_connected,
        "lastError": listener.last_error,
        "connections": get_broker().connection_count,
        "heartbeatSeconds": settings.REALTIME_HEARTBEAT_SECONDS,
    }


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def _frame(event_type: str, payload: dict, event_id: str | None = None) -> bytes:
    lines = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_type}")
    lines.append(f"data: {json.dumps(payload, separators=(',', ':'))}")
    return ("\n".join(lines) + "\n\n").encode()
