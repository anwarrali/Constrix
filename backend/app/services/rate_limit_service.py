from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.rate_limit import RateLimitHit


def _cutoff(window_seconds: int, now: datetime) -> datetime:
    return now - timedelta(seconds=window_seconds)


def count_recent(db: Session, *, scope: str, key: str, window_seconds: int,
                 now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    return db.query(RateLimitHit).filter(
        RateLimitHit.scope == scope,
        RateLimitHit.key == key,
        RateLimitHit.created_at >= _cutoff(window_seconds, now),
    ).count()


def seconds_since_last(db: Session, *, scope: str, key: str,
                       now: datetime | None = None) -> float | None:
    now = now or datetime.now(timezone.utc)
    last = db.query(RateLimitHit).filter(
        RateLimitHit.scope == scope, RateLimitHit.key == key,
    ).order_by(RateLimitHit.created_at.desc()).first()
    if not last:
        return None
    stamp = last.created_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return (now - stamp).total_seconds()


def seconds_until_slot_frees(db: Session, *, scope: str, key: str,
                            window_seconds: int, limit: int,
                            now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    if limit <= 0:
        return float(window_seconds)
    row = db.query(RateLimitHit.created_at).filter(
        RateLimitHit.scope == scope,
        RateLimitHit.key == key,
        RateLimitHit.created_at >= _cutoff(window_seconds, now),
    ).order_by(RateLimitHit.created_at.desc()).offset(limit - 1).limit(1).first()
    if row is None:
        return 0.0
    stamp = row[0]
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return max(0.0, window_seconds - (now - stamp).total_seconds())


def record_hit(db: Session, *, scope: str, key: str, now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    db.add(RateLimitHit(scope=scope, key=key, created_at=now))
    db.flush()


def clear(db: Session, *, scope: str, key: str) -> None:
    db.query(RateLimitHit).filter(
        RateLimitHit.scope == scope, RateLimitHit.key == key,
    ).delete(synchronize_session=False)


def prune(db: Session, *, older_than_seconds: int = 86_400,
          now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    return db.query(RateLimitHit).filter(
        RateLimitHit.created_at < _cutoff(older_than_seconds, now),
    ).delete(synchronize_session=False)
