from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.enums import UserStatus
from app.models.project import ProjectMember
from app.models.user import User
from app.services.authorization import has_permission

NOT_A_MEMBER = "Every assignee must be an active member of this project"
CANNOT_EXECUTE = "This person cannot be assigned execution work on this project"
NOT_A_REVIEWER = "Every reviewer must be an active office member of this project who may review work"


def assignee_refusal(
    db: Session, project_id: uuid.UUID, membership: ProjectMember | None, user: User | None
) -> str | None:
    if (
        membership is None
        or not membership.is_active
        or user is None
        or user.status != UserStatus.ACTIVE
    ):
        return NOT_A_MEMBER
    if not has_permission(db, user, "task.update_progress", project_id):
        return CANNOT_EXECUTE
    return None


def reviewer_refusal(
    db: Session, project_id: uuid.UUID, membership: ProjectMember | None, user: User | None
) -> str | None:
    if (
        membership is None
        or not membership.is_active
        or user is None
        or user.status != UserStatus.ACTIVE
        or membership.party_id is not None
    ):
        return NOT_A_REVIEWER
    if not user.is_internal:
        from app.services import rbac
        # An outside consultant with the External Reviewer role may be named
        # a reviewer; naming them is what grants the review authority.
        if not (rbac.holds_external_reviewer_role(db, user)
                and "task.review" in rbac.role_permission_codes(db, user.org_role_id)):
            return NOT_A_REVIEWER
        return None
    if not has_permission(db, user, "task.review", project_id):
        return NOT_A_REVIEWER
    return None
