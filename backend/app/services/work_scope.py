from __future__ import annotations

import uuid

from sqlalchemy import false, or_
from sqlalchemy.orm import Session

from app.models.project import ProjectMember
from app.models.task import Task
from app.models.user import User
from app.services import rbac
from app.services.authorization import has_permission

ALL_DISCIPLINES = "project.view_all_disciplines"
ALL_TASKS = "task.view_all"


def sees_all_disciplines(db: Session, user: User, project_id: uuid.UUID) -> bool:
    return has_permission(db, user, ALL_DISCIPLINES, project_id)


def scoped_discipline_codes(
    db: Session, user: User, project_id: uuid.UUID
) -> set[str] | None:
    if sees_all_disciplines(db, user, project_id):
        return None
    codes = rbac.discipline_codes(rbac.disciplines_for_member(db, user.id, project_id))
    return codes or None


def narrow_to_disciplines(query, task_id_column, db: Session, user: User, project_id):
    codes = scoped_discipline_codes(db, user, project_id)
    if codes is None:
        return query
    task_ids = db.query(Task.id).filter(
        Task.project_id == project_id, Task.discipline.in_(codes),
    ).scalar_subquery()
    return query.filter(or_(task_id_column.is_(None), task_id_column.in_(task_ids)))


def task_is_in_scope(db: Session, user: User, project_id, task: Task | None) -> bool:
    codes = scoped_discipline_codes(db, user, project_id)
    if codes is None or task is None:
        return True
    return (task.discipline or None) in codes


def sees_all_tasks(db: Session, user: User, project_id: uuid.UUID) -> bool:
    return has_permission(db, user, ALL_TASKS, project_id)


def reviewable_task_ids(db: Session, user: User, project_id: uuid.UUID) -> set[uuid.UUID]:
    from app.services.consultant_approval_service import can_consultant_review_task

    if not has_permission(db, user, "task.review", project_id):
        return set()
    candidates = db.query(Task).filter(
        Task.project_id == project_id, Task.review_required.is_(True),
    ).all()
    return {
        task.id for task in candidates
        if can_consultant_review_task(db, user, task)
    }


def narrow_to_own_work(query, db: Session, user: User, project_id: uuid.UUID):
    if sees_all_tasks(db, user, project_id):
        return query
    reviewable = reviewable_task_ids(db, user, project_id)
    condition = Task.assignees.any(User.id == user.id)
    if reviewable:
        condition = or_(condition, Task.id.in_(reviewable))
    return query.filter(condition)


def narrow_to_own_work_across(query, db: Session, user: User, project_ids):
    # Scope is decided per project: a person may see every task in one project
    # and only their own work in another.
    conditions = []
    for project_id in project_ids:
        if sees_all_tasks(db, user, project_id):
            conditions.append(Task.project_id == project_id)
            continue
        own = Task.assignees.any(User.id == user.id)
        reviewable = reviewable_task_ids(db, user, project_id)
        if reviewable:
            own = or_(own, Task.id.in_(reviewable))
        conditions.append((Task.project_id == project_id) & own)
    if not conditions:
        return query.filter(false())
    return query.filter(or_(*conditions))


def can_see_task(db: Session, user: User, task: Task) -> bool:
    if sees_all_tasks(db, user, task.project_id):
        return True
    if any(assignee.id == user.id for assignee in task.assignees):
        return True
    from app.services.consultant_approval_service import can_consultant_review_task

    return (
        has_permission(db, user, "task.review", task.project_id)
        and can_consultant_review_task(db, user, task)
    )


def report_discipline_id(db: Session, user: User, project_id, task: Task | None):
    from app.models.rbac import Discipline

    codes: list[str] = []
    if task is not None and task.discipline:
        codes.append(task.discipline)
    else:
        held = rbac.disciplines_for_member(db, user.id, project_id)
        if len(held) == 1:
            codes.append(held[0].code)
    for code in codes:
        match = db.query(Discipline).filter(
            Discipline.code == code,
        ).order_by(Discipline.organization_id.nullslast()).first()
        if match is not None:
            return match.id
    return None


def is_site_engineer(db: Session, user: User, project_id: uuid.UUID) -> bool:
    return rbac.membership_context(db, user.id, project_id).is_site_engineer


def site_engineer_ids(
    db: Session, project_id: uuid.UUID, *, discipline_codes: set[str] | None = None
) -> set[uuid.UUID]:
    members = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.is_active.is_(True),
        ProjectMember.is_site_engineer.is_(True),
    ).all()
    if discipline_codes is None:
        return {member.user_id for member in members}
    matched = set()
    for member in members:
        held = rbac.discipline_codes(
            rbac.disciplines_for_member(db, member.user_id, project_id)
        )
        if held & discipline_codes:
            matched.add(member.user_id)
    return matched
