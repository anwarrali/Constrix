from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import event, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.device_token import DeviceToken
from app.services.push.base import DeliveryStatus, PushMessage, PushResult
from app.services.push.fcm import get_provider

logger = logging.getLogger("uvicorn.error").getChild("push")

_QUEUE_KEY = "_pending_push_messages"


def queue_push(db: Session, user_id: uuid.UUID, message: PushMessage) -> None:
    if not settings.PUSH_ENABLED:
        return
    if message.data.get("entityType") == "AI_INSIGHT" and message.notification_id:
        from app.services.jobs import enqueue
        enqueue(db, "push.deliver_notification",
                {"notification_id": message.notification_id, "user_id": user_id},
                dedupe_key=f"push:{message.notification_id}:{user_id}")
        return
    db.info.setdefault(_QUEUE_KEY, []).append((user_id, message))


def _drain(session: Session) -> list[tuple[uuid.UUID, PushMessage]]:
    return session.info.pop(_QUEUE_KEY, []) or []


@event.listens_for(SessionLocal, "after_commit")
def _dispatch_after_commit(session: Session) -> None:
    if session.in_nested_transaction():
        return
    pending = _drain(session)
    if not pending:
        return
    for user_id, message in pending:
        _spawn(user_id, message)


@event.listens_for(SessionLocal, "after_rollback")
def _discard_after_rollback(session: Session) -> None:
    if session.in_nested_transaction():
        return
    _drain(session)


def _spawn(user_id: uuid.UUID, message: PushMessage) -> None:
    if not settings.PUSH_ENABLED:
        return
    if settings.PUSH_SYNCHRONOUS:
        send_to_user(user_id, message)
        return
    thread = threading.Thread(
        target=_send_guarded, args=(user_id, message), name="push-dispatch", daemon=True
    )
    thread.start()


def _send_guarded(user_id: uuid.UUID, message: PushMessage) -> None:
    try:
        send_to_user(user_id, message)
    except Exception:  # pragma: no cover - defensive; a thread must not die loud
        logger.exception("push dispatch failed for user %s", user_id)


def active_tokens_for_users(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(DeviceToken.user_id, DeviceToken.token)
        .where(DeviceToken.user_id.in_(user_ids), DeviceToken.is_active.is_(True))
    ).all()
    grouped: dict[uuid.UUID, list[str]] = {}
    for row_user_id, token in rows:
        grouped.setdefault(row_user_id, []).append(token)
    return grouped


def send_to_user(user_id: uuid.UUID, message: PushMessage) -> list[PushResult]:
    db = SessionLocal()
    try:
        if message.notification_id:
            from app.models.notification import Notification
            notification = db.get(Notification, message.notification_id)
            if notification is None or notification.user_id != user_id:
                return []
        if message.data.get("entityType") == "AI_INSIGHT":
            from app.models.ifc import AIInsight
            from app.models.user import User
            from app.services.insight_access import can_read_insight
            insight = db.get(AIInsight, uuid.UUID(message.data["entityId"]))
            person = db.get(User, user_id)
            if not person or not insight or not can_read_insight(db,person,insight):
                return []
        tokens = active_tokens_for_users(db, [user_id]).get(user_id, [])
        if not tokens:
            return []
        from app.services.jobs.ownership import current_job, assert_owned
        if current_job.get() is not None:
            assert_owned(db, current_job.get())
        results = get_provider().send(tokens, message)
        apply_results(db, results)
        db.commit()
        return results
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def apply_results(db: Session, results: list[PushResult]) -> None:
    now = datetime.now(timezone.utc)
    dead = [result.token for result in results if result.should_deactivate]
    alive = [result.token for result in results if result.status is DeliveryStatus.SENT]

    if dead:
        reasons = {
            result.token: (result.detail or "rejected by provider")[:200]
            for result in results
            if result.should_deactivate
        }
        for token in dead:
            db.execute(
                update(DeviceToken)
                .where(DeviceToken.token == token)
                .values(is_active=False, deactivated_reason=reasons[token], updated_at=now)
            )
        logger.info("deactivated %s push token(s) rejected by the provider", len(dead))

    if alive:
        db.execute(
            update(DeviceToken).where(DeviceToken.token.in_(alive)).values(last_used_at=now)
        )

    failed = [r for r in results if r.status is DeliveryStatus.TRANSIENT_FAILURE]
    if failed:
        logger.warning(
            "%s push delivery(ies) failed transiently: %s",
            len(failed),
            failed[0].detail,
        )
