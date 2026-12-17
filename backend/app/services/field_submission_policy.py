from __future__ import annotations


SUBMITTED = "SUBMITTED"
VERIFIED = "VERIFIED"
REJECTED = "REJECTED"
PHOTO_DIRECTIONS = {"FRONT", "BACK", "LEFT", "RIGHT", "TOP", "DETAIL", "OTHER"}
AUDIT_ACTIONS = {
    SUBMITTED: "field_evidence_submitted",
    VERIFIED: "field_evidence_verified",
    REJECTED: "field_evidence_rejected",
}


def evidence_submission_allowed(
    *,
    holds_permission: bool,
    active: bool,
    member_active: bool,
    member_project_id: str | None,
    task_project_id: str,
    assigned_to_task: bool,
    manages_work: bool = False,
) -> bool:
    return (
        holds_permission
        and active
        and member_active
        and member_project_id == task_project_id
        and (assigned_to_task or manages_work)
    )


def evidence_review_allowed(
    *,
    holds_permission: bool,
    active: bool,
    member_active: bool,
    member_project_id: str | None,
    submission_project_id: str,
    assigned_to_task: bool,
    reviews_work: bool = False,
    reviewer_id: str,
    submitted_by_id: str,
) -> bool:
    return (
        holds_permission
        and active
        and member_active
        and member_project_id == submission_project_id
        and (assigned_to_task or reviews_work)
        and reviewer_id != submitted_by_id
    )


def validate_photo_directions(
    directions: list[str | None], photo_count: int
) -> list[str | None]:
    if len(directions) != photo_count:
        raise ValueError("Direction count must match photo count")
    if any(value is not None and value not in PHOTO_DIRECTIONS for value in directions):
        raise ValueError("Unsupported photo direction")
    return directions


def can_review_submission(current_status: str) -> bool:
    return current_status == SUBMITTED


def valid_rejection_reason(reason: str | None) -> bool:
    return bool(reason and len(reason.strip()) >= 3)


def notification_recipients(
    event: str, reviewer_ids: set[str], submitted_by_id: str
) -> set[str]:
    return set(reviewer_ids) if event == SUBMITTED else {submitted_by_id}


def initial_status(verification_required: bool) -> str:
    return SUBMITTED if verification_required else VERIFIED


def verification_preserves_official_task(
    task_status: str, progress: float, review_status: str | None
) -> tuple[str, float, str | None]:
    return task_status, progress, review_status
