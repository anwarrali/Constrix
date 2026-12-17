from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.project import ProjectViewState

FIRST_VISIT_FALLBACK_DAYS = 7


def visit_boundary(state: ProjectViewState | None, *, now: datetime | None = None) -> tuple[datetime, bool]:
    now = now or datetime.now(timezone.utc)
    if state and state.previous_viewed_at:
        return state.previous_viewed_at, False
    return now - timedelta(days=FIRST_VISIT_FALLBACK_DAYS), True


def record_visit(db: Session, *, user_id: uuid.UUID, project_id: uuid.UUID,
                 now: datetime | None = None) -> ProjectViewState:
    now = now or datetime.now(timezone.utc)
    state = db.query(ProjectViewState).filter(
        ProjectViewState.user_id == user_id, ProjectViewState.project_id == project_id,
    ).first()
    if state:
        state.previous_viewed_at = state.last_viewed_at
        state.last_viewed_at = now
        state.view_count += 1
    else:
        state = ProjectViewState(user_id=user_id, project_id=project_id,
                                 last_viewed_at=now, previous_viewed_at=None, view_count=1)
        db.add(state)
    return state
