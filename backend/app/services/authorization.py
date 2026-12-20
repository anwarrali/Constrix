from __future__ import annotations

import uuid

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, user_can_see_project_record, user_has_project_access
from app.core.permission_catalogue import BY_CODE, CATALOGUE
from app.db.database import get_db
from app.models.enums import UserStatus
from app.models.permission import ConsultantEngineerScope, UserPermissionOverride
from app.models.project import Project
from app.models.user import User
from app.services import rbac


def _user_overrides(db: Session, user_id: uuid.UUID) -> list[UserPermissionOverride]:
    return db.query(UserPermissionOverride).filter(
        UserPermissionOverride.user_id == user_id
    ).all()


def _apply_user_overrides(
    db: Session, user: User, project_id: uuid.UUID | None, granted: set[str]
) -> set[str]:
    overrides = _user_overrides(db, user.id)
    for row in sorted(overrides, key=lambda item: item.project_id is not None):
        if row.permission_code not in BY_CODE:
            continue
        if row.project_id is not None and row.project_id != project_id:
            continue
        granted.add(row.permission_code) if row.allowed else granted.discard(row.permission_code)
    return granted


def effective_permissions(
    db: Session, user: User, project_id: uuid.UUID | None = None
) -> set[str]:
    if user.status != UserStatus.ACTIVE:
        return set()
    granted = rbac.resolved_permissions(db, user, project_id)

    granted = _apply_user_overrides(db, user, project_id, granted)

    if rbac.holds_office_admin_role(db, user):
        granted |= {item.code for item in CATALOGUE if item.admin_locked}

    if rbac.is_external_participant(db, user, project_id):
        keeps_review = "task.review" in granted and rbac.is_named_external_reviewer(db, user, project_id)
        granted -= rbac.NON_PROJECT_SCOPED
        granted -= rbac.NEVER_EXTERNAL
        if rbac.holds_external_reviewer_role(db, user):
            # A project role (an old consultant role, say) never widens what an
            # outside reviewer may do beyond their External Reviewer role.
            granted &= rbac.role_permission_codes(db, user.org_role_id) - {"task.review"}
        if keeps_review:
            # The one office authority an outsider may hold: reviewing the work
            # this project named them to review.
            granted.add("task.review")
    if project_id is not None:
        work = user_has_project_access(db, user, project_id)
        record = work or user_can_see_project_record(db, user, project_id)
        def reachable(code: str) -> bool:
            permission = BY_CODE.get(code)
            if permission is None or not permission.project_scoped or work:
                return True
            return record and permission.registry
        granted = {code for code in granted if reachable(code)}

    return granted


GRANTED_BY_ROLE = "granted_by_role"
GRANTED_BY_PROJECT_ROLE = "granted_by_project_role"
GRANTED_TO_USER = "granted_to_user"
GRANTED_ON_PROJECT = "granted_on_project"
ADMIN_LOCKED = "admin_locked"
DENIED_FOR_USER = "denied_for_user"
DENIED_ON_PROJECT = "denied_on_project"
BLOCKED_EXTERNAL = "blocked_external"
BLOCKED_PROJECT_ACCESS = "blocked_project_access"
ACCOUNT_INACTIVE = "account_inactive"
NOT_GRANTED = "not_granted"


def explain_permissions(
    db: Session, user: User, project_id: uuid.UUID | None = None
) -> dict[str, dict]:
    effective = effective_permissions(db, user, project_id)
    overrides = _user_overrides(db, user.id)
    global_rows = {row.permission_code: row.allowed for row in overrides if row.project_id is None}
    project_rows = {
        row.permission_code: row.allowed for row in overrides
        if project_id is not None and row.project_id == project_id
    }
    office_role = rbac.role_permission_codes(db, rbac.office_role_id(db, user, user.org_role_id))
    context = rbac.membership_context(db, user.id, project_id)
    project_role = (
        rbac.role_permission_codes(db, rbac.office_role_id(db, user, context.member.project_role_id))
        if context.member is not None and context.member.project_role_id is not None else set()
    )
    external = rbac.is_external_participant(db, user, project_id)
    office_admin = rbac.holds_office_admin_role(db, user)
    active = user.status == UserStatus.ACTIVE

    result: dict[str, dict] = {}
    for item in CATALOGUE:
        code = item.code
        held = code in effective
        at_scope = project_rows.get(code, global_rows.get(code))
        if not active:
            reason = ACCOUNT_INACTIVE
        elif held:
            if project_rows.get(code) is True:
                reason = GRANTED_ON_PROJECT
            elif global_rows.get(code) is True and code not in project_rows:
                reason = GRANTED_TO_USER
            elif code in office_role:
                reason = GRANTED_BY_ROLE
            elif code in project_role:
                reason = GRANTED_BY_PROJECT_ROLE
            elif office_admin and item.admin_locked:
                reason = ADMIN_LOCKED
            else:
                reason = GRANTED_BY_ROLE
        elif project_rows.get(code) is False:
            reason = DENIED_ON_PROJECT
        elif global_rows.get(code) is False and code not in project_rows:
            reason = DENIED_FOR_USER
        elif external and (code in office_role or code in project_role or at_scope):
            reason = BLOCKED_EXTERNAL
        elif project_id is not None and (code in office_role or code in project_role or at_scope):
            reason = BLOCKED_PROJECT_ACCESS
        else:
            reason = NOT_GRANTED
        result[code] = {
            "held": held, "reason": reason,
            "role_grants": code in office_role or code in project_role,
            "override": at_scope,
        }
    return result


def governing_role(db: Session, user: User):
    return rbac.get_role(db, rbac.office_role_id(db, user, user.org_role_id))


def has_permission(
    db: Session, user: User, code: str, project_id: uuid.UUID | None = None
) -> bool:
    permission = BY_CODE.get(code)
    if permission is None:
        return False
    if code not in effective_permissions(db, user, project_id):
        return False
    if permission.project_scoped and project_id is not None:
        if permission.registry:
            return user_can_see_project_record(db, user, project_id)
        return user_has_project_access(db, user, project_id)
    return True


def can_run_project(db: Session, user: User) -> bool:
    return rbac.is_staffable(db, user) and has_permission(db, user, "project.manage_members")


def can_be_project_client(db: Session, user: User) -> bool:
    return (
        user.status == UserStatus.ACTIVE
        and not user.is_internal
        and has_permission(db, user, "client_portal.view")
    )


def can_view_all_projects_effective(db: Session, user: User) -> bool:
    cached = getattr(user, "_view_all_projects_effective", None)
    if cached is not None:
        return cached[0]
    result = has_permission(db, user, "platform.view_all_projects")
    user._view_all_projects_effective = (result,)
    return result


def can_work_in_all_projects_effective(db: Session, user: User) -> bool:
    cached = getattr(user, "_work_in_all_projects_effective", None)
    if cached is not None:
        return cached[0]
    result = has_permission(db, user, "platform.work_in_all_projects")
    user._work_in_all_projects_effective = (result,)
    return result


def require(db: Session, user: User, code: str, project_id: uuid.UUID | None = None) -> None:
    if not has_permission(db, user, code, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You do not have permission to {BY_CODE[code].label.lower()}"
            if code in BY_CODE else "Insufficient permissions for this action",
        )


def projects_with_permission(
    db: Session, user: User, code: str, project_ids: list[uuid.UUID] | None
) -> list[uuid.UUID]:
    if project_ids is None:
        project_ids = [row for (row,) in db.query(Project.id).all()]
    return [pid for pid in project_ids if has_permission(db, user, code, pid)]


def require_permission(code: str):
    def dependency(
        db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
    ) -> User:
        require(db, current_user, code)
        return current_user

    return dependency


def manageable_project(
    db: Session, user: User, project_id: uuid.UUID, code: str
) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    require(db, user, code, project_id)
    return project


def consultant_engineer_scope(
    db: Session, project_id: uuid.UUID, consultant_id: uuid.UUID
) -> set[uuid.UUID]:
    return {
        row.engineer_user_id
        for row in db.query(ConsultantEngineerScope).filter(
            ConsultantEngineerScope.project_id == project_id,
            ConsultantEngineerScope.consultant_user_id == consultant_id,
        ).all()
    }


def consultant_covers_engineers(
    db: Session, project_id: uuid.UUID, consultant_id: uuid.UUID,
    engineer_ids: set[uuid.UUID],
) -> bool:
    scope = consultant_engineer_scope(db, project_id, consultant_id)
    if not scope:
        return True
    return bool(scope & engineer_ids) if engineer_ids else False
