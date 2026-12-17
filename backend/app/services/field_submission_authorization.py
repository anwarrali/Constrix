from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.deps import user_has_project_access
from app.models.enums import FieldSubmissionStatus, UserStatus
from app.models.field_submission import FieldSubmission
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.user import User
from app.services.authorization import has_permission
from app.services.field_submission_policy import (
    evidence_review_allowed,
    evidence_submission_allowed,
)


def _membership(db: Session, user: User, project_id) -> ProjectMember | None:
    return db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id,
    ).first()


def can_submit_field_evidence(db: Session, user: User, task: Task) -> bool:
    membership = _membership(db, user, task.project_id)
    return evidence_submission_allowed(
        holds_permission=has_permission(
            db, user, "field_evidence.submit", task.project_id
        ),
        active=user.status == UserStatus.ACTIVE,
        member_active=bool(membership and membership.is_active),
        member_project_id=str(membership.project_id) if membership else None,
        task_project_id=str(task.project_id),
        assigned_to_task=any(assignee.id == user.id for assignee in task.assignees),
        manages_work=has_permission(db, user, "task.edit", task.project_id),
    )


def can_review_field_submission(
    db: Session, user: User, submission: FieldSubmission
) -> bool:
    membership = _membership(db, user, submission.project_id)
    return evidence_review_allowed(
        holds_permission=has_permission(
            db, user, "field_evidence.verify", submission.project_id
        ),
        active=user.status == UserStatus.ACTIVE,
        member_active=bool(membership and membership.is_active),
        member_project_id=str(membership.project_id) if membership else None,
        submission_project_id=str(submission.project_id),
        assigned_to_task=any(
            assignee.id == user.id for assignee in submission.task.assignees
        ),
        reviews_work=has_permission(db, user, "task.review", submission.project_id),
        reviewer_id=str(user.id),
        submitted_by_id=str(submission.submitted_by_id),
    )


def verification_required(db: Session, project_id) -> bool:
    project = db.get(Project, project_id)
    return bool(project is None or project.field_evidence_verification_required)


def can_view_field_submission(
    db: Session, user: User, submission: FieldSubmission
) -> bool:
    if not user_has_project_access(db, user, submission.project_id):
        return False
    if submission.submitted_by_id == user.id:
        return True
    if can_review_field_submission(db, user, submission):
        return True

    project = db.get(Project, submission.project_id)
    if project and project.project_manager_id == user.id:
        return True
    if project and project.owner_id == user.id:
        return submission.status == FieldSubmissionStatus.VERIFIED
    if has_permission(db, user, "task.view", submission.project_id) and user.is_internal:
        return True
    return submission.status == FieldSubmissionStatus.VERIFIED


def authorized_reviewer_ids(db: Session, task: Task) -> set:
    return {
        user.id
        for user in task.assignees
        if has_permission(db, user, "field_evidence.verify", task.project_id)
    }


def can_manage_project_photo_categories(
    db: Session, user: User, project_id
) -> bool:
    return bool(db.get(Project, project_id)) and has_permission(
        db, user, "project.manage_members", project_id
    )


def can_categorize_field_photo(
    db: Session, user: User, submission: FieldSubmission
) -> bool:
    if submission.submitted_by_id == user.id:
        return (
            submission.status == FieldSubmissionStatus.SUBMITTED
            and can_submit_field_evidence(db, user, submission.task)
        )
    return can_review_field_submission(db, user, submission)


def can_view_project_photo_archive(db: Session, user: User, project_id) -> bool:
    return user_has_project_access(db, user, project_id)
