from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import VoiceAnalysisStatus
from app.models.task import Task
from app.models.user import User
from app.models.voice_action import VoiceActionDraft
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.voice_analysis import (
    ConstructionVoiceResult,
    SuggestedActionType,
    VoiceQueryTopic,
    VoiceRequestKind,
)
from app.services.voice_action_requirements import (
    TARGET_ISSUE,
    TARGET_TASK,
    apply_answer,
    issue_status_value,
    missing_fields,
    priority_value,
)
from app.services.voice_dates import resolve_spoken_date
from app.services.voice_entity_resolution import (
    assignable_people,
    authorized_issues,
    match_issue,
    match_people,
    resolve_recipients,
)
from app.services.voice_task_matcher import (
    match_by_position,
    match_task,
    normalize,
)

logger = logging.getLogger(__name__)

FOLLOW_UP_CONFIDENCE = 0.45

_TEXT_ANSWER_PATHS = frozenset({
    "payload.issue",
    "payload.taskTitle",
    "payload.description",
    "payload.content",
    "payload.summaryText",
    "payload.comments",
})


def find_open_request(
    db: Session, *, user: User, project_id, exclude_id=None
) -> VoiceAnalysis | None:
    window = max(1, int(settings.VOICE_CONVERSATION_WINDOW_MINUTES))
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=window)
    query = db.query(VoiceAnalysis).filter(
        VoiceAnalysis.user_id == user.id,
        VoiceAnalysis.project_id == project_id,
        VoiceAnalysis.status == VoiceAnalysisStatus.NEEDS_CLARIFICATION,
        VoiceAnalysis.created_at >= cutoff,
    )
    if exclude_id is not None:
        query = query.filter(VoiceAnalysis.id != exclude_id)
    return query.order_by(VoiceAnalysis.created_at.desc()).first()


def outstanding_drafts(command: VoiceAnalysis) -> list[VoiceActionDraft]:
    return [draft for draft in command.action_drafts if draft.missing_fields]


def pending_summary(command: VoiceAnalysis, *, include_open_question: bool = False) -> dict:
    spoken_earlier = command.raw_transcript or command.normalized_transcript or ""
    drafts = outstanding_drafts(command)
    if drafts:
        draft = drafts[0]
        return {
            "wasAskedFor": list(draft.missing_fields),
            "alreadyUnderstood": dict(
                draft.user_edited_payload or draft.extracted_payload or {}
            ),
            "spokenEarlier": spoken_earlier,
        }
    asked = list(command.clarifications) if include_open_question else []
    if not asked:
        return {}
    latest = asked[-1]
    return {
        "wasAsked": latest.question_ar or latest.question_en,
        "spokenEarlier": spoken_earlier,
        **({"answeredWith": latest.answer_text} if latest.answer_text else {}),
    }


def is_possible_answer(result: ConstructionVoiceResult) -> bool:
    if result.suggested_actions:
        return False
    asked = result.request_kind in {
        VoiceRequestKind.QUESTION, VoiceRequestKind.REASONING
    }
    return not (asked and result.query.topic != VoiceQueryTopic.UNKNOWN)


def _proposed_payload(result: ConstructionVoiceResult, action_type: str) -> dict:
    for action in result.suggested_actions:
        if action.type.value == action_type:
            return action.payload_dict()
    return {}


def _payload_date(value):
    from app.services.voice_entity_resolution import resolve_date_field

    text = str(value or "").strip()
    return resolve_date_field(text) if text else None


_TEXT_PAYLOAD_KEYS: dict[str, tuple[str, ...]] = {
    "payload.issue": ("title", "description"),
    "payload.taskTitle": ("title",),
    "payload.description": ("description",),
    "payload.content": ("content",),
    "payload.summaryText": ("summaryText",),
    "payload.comments": ("comments",),
}


def _proposed_text(path: str, proposed: dict) -> str:
    for key in _TEXT_PAYLOAD_KEYS.get(path, ()):
        text = str(proposed.get(key) or "").strip()
        if text:
            return text
    return ""


def continues_pending(
    result: ConstructionVoiceResult,
    pending: VoiceAnalysis,
    tasks: list[Task],
    spoken: str = "",
) -> bool:
    drafts = outstanding_drafts(pending)
    if not drafts or not result.suggested_actions:
        return False
    open_types = {draft.action_type for draft in drafts}
    for action in result.suggested_actions:
        if action.type.value not in open_types or action.target_id is not None:
            return False
    heard = spoken or result.original_transcript or result.normalized_transcript or ""
    named = _resolve_task(heard, result, tasks)
    resolved = {draft.target_entity_id for draft in drafts if draft.target_entity_id}
    if named is not None and resolved and named.id not in resolved:
        return False
    return True


def merge_followup(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    pending: VoiceAnalysis,
    tasks: list[Task],
) -> bool:
    drafts = outstanding_drafts(pending)
    if not drafts:
        return False

    spoken = (command.raw_transcript or command.normalized_transcript or "").strip()
    filled_any = False
    carried: list[dict] = []

    for draft in drafts:
        action_type = SuggestedActionType(draft.action_type)
        payload = dict(draft.user_edited_payload or draft.extracted_payload or {})
        target_id = draft.target_entity_id
        snapshot = draft.target_snapshot
        resolved_fields: list[str] = []
        proposed = _proposed_payload(result, draft.action_type)

        for path in list(draft.missing_fields):
            if path == TARGET_TASK and target_id is None:
                task = _resolve_task(spoken, result, tasks)
                if task is not None:
                    target_id = task.id
                    snapshot = {
                        "taskId": str(task.id),
                        "status": task.status.value,
                        "progressPercentage": float(task.progress_percentage or 0),
                        "updatedAt": task.updated_at.isoformat(),
                    }
                    resolved_fields.append(path)
                continue
            if path == TARGET_ISSUE and target_id is None:
                issue_id, _ = match_issue(spoken, authorized_issues(
                    db, project_id=command.project_id
                ))
                if issue_id is not None:
                    target_id = issue_id
                    resolved_fields.append(path)
                continue
            if path == "payload.progressPercentage":
                figure = (
                    float(result.progress.percentage)
                    if result.progress.mentioned
                    and result.progress.percentage is not None
                    else proposed.get("progressPercentage")
                )
                if figure is not None:
                    payload["progressPercentage"] = float(figure)
                    resolved_fields.append(path)
                continue
            if path == "payload.dueDate":
                found = resolve_spoken_date(spoken) or _payload_date(
                    proposed.get("dueDate")
                )
                if found is not None and found.value is not None:
                    payload["dueDate"] = found.value.isoformat()
                    resolved_fields.append(path)
                continue
            if path == "payload.priority":
                matched = priority_value(spoken) or priority_value(
                    str(proposed.get("priority") or "")
                )
                if matched:
                    payload["priority"] = matched
                    resolved_fields.append(path)
                continue
            if path == "payload.issueStatus":
                matched = issue_status_value(spoken) or issue_status_value(
                    str(proposed.get("issueStatus") or "")
                )
                if matched:
                    payload["issueStatus"] = matched
                    resolved_fields.append(path)
                continue
            if path in {"payload.recipients", "payload.assignee"}:
                people = (
                    match_people(
                        spoken, assignable_people(db, project_id=command.project_id)
                    )
                    if path == "payload.assignee"
                    else resolve_recipients(
                        db,
                        project_id=command.project_id,
                        speaker_id=user.id,
                        spoken=spoken,
                    )
                )
                if len(people) == 1:
                    key = (
                        "assigneeIds" if path == "payload.assignee" else "recipientIds"
                    )
                    payload[key] = [str(people[0].user_id)]
                    resolved_fields.append(path)
                continue
            if path in _TEXT_ANSWER_PATHS:
                said = _proposed_text(path, proposed) or (
                    spoken if spoken and not _is_positional_only(spoken) else ""
                )
                if said:
                    payload = apply_answer(path, payload, said)
                    resolved_fields.append(path)

        if resolved_fields:
            filled_any = True
        carried.append({
            "action_type": draft.action_type,
            "payload": payload,
            "target_id": target_id,
            "snapshot": snapshot,
            "confidence": float(draft.confidence),
            "risk_level": draft.risk_level,
            "required_evidence": list(draft.required_evidence or []),
            "warnings": list(draft.warnings or []),
            "missing": missing_fields(
                action_type, payload, has_target=target_id is not None
            ),
        })

    if not filled_any:
        return False

    _attach(command, carried)

    command.provider_metadata = {
        **(command.provider_metadata or {}),
        "continuedFrom": str(pending.id),
    }
    close(db, pending, reason="continued", successor=command)
    logger.info(
        "voice request %s continued by %s (%s draft(s))",
        pending.id, command.id, len(carried),
    )
    return True


def close(
    db: Session,
    pending: VoiceAnalysis,
    *,
    reason: str,
    successor: VoiceAnalysis | None = None,
) -> None:
    if pending.status not in {
        VoiceAnalysisStatus.NEEDS_CLARIFICATION,
        VoiceAnalysisStatus.READY_FOR_CONFIRMATION,
    }:
        return
    from app.services.voice_command_service import transition

    transition(pending, VoiceAnalysisStatus.CANCELLED)
    pending.provider_metadata = {
        **(pending.provider_metadata or {}),
        "closedReason": reason,
        **({"supersededBy": str(successor.id)} if successor is not None else {}),
    }


_CORRECTION_MARKERS: tuple[str, ...] = (
    "لا قصدي", "لا انا قصدي", "قصدي", "مش هاي", "مش هذي", "مش هيك", "بدل",
    "غلط", "خطا", "صحح", "عدل", "لا مش",
    "no i meant", "i meant", "actually", "instead", "not that", "correction",
)

CORRECTION_WINDOW_MINUTES = 20


def find_correctable_request(
    db: Session, *, user: User, project_id, exclude_id=None
) -> VoiceAnalysis | None:
    window = max(1, int(settings.VOICE_CONVERSATION_WINDOW_MINUTES))
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=window)
    query = db.query(VoiceAnalysis).filter(
        VoiceAnalysis.user_id == user.id,
        VoiceAnalysis.project_id == project_id,
        VoiceAnalysis.status.in_([
            VoiceAnalysisStatus.NEEDS_CLARIFICATION,
            VoiceAnalysisStatus.READY_FOR_CONFIRMATION,
        ]),
        VoiceAnalysis.created_at >= cutoff,
    )
    if exclude_id is not None:
        query = query.filter(VoiceAnalysis.id != exclude_id)
    return query.order_by(VoiceAnalysis.created_at.desc()).first()


def is_correction(spoken: str, result: ConstructionVoiceResult) -> bool:
    if result.suggested_actions:
        return False
    text = normalize(spoken)
    if not text:
        return False
    if any(normalize(marker) in text for marker in _CORRECTION_MARKERS):
        return True
    words = text.split()
    return len(words) > 1 and words[0] in {"لا", "لاء", "no", "nope"}


def apply_correction(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    pending: VoiceAnalysis,
    tasks: list[Task],
) -> bool:
    drafts = list(pending.action_drafts)
    if not drafts:
        return False
    spoken = (command.raw_transcript or command.normalized_transcript or "").strip()

    changed = False
    carried: list[dict] = []
    for draft in drafts:
        action_type = SuggestedActionType(draft.action_type)
        payload = dict(draft.user_edited_payload or draft.extracted_payload or {})
        target_id = draft.target_entity_id
        snapshot = draft.target_snapshot

        task = _resolve_task(spoken, result, tasks)
        if task is not None and task.id != target_id and draft.target_entity_type != "ISSUE":
            target_id = task.id
            snapshot = {
                "taskId": str(task.id),
                "status": task.status.value,
                "progressPercentage": float(task.progress_percentage or 0),
                "updatedAt": task.updated_at.isoformat(),
            }
            changed = True
        if result.progress.mentioned and result.progress.percentage is not None:
            if payload.get("progressPercentage") != float(result.progress.percentage):
                payload["progressPercentage"] = float(result.progress.percentage)
                changed = True
        if "dueDate" in payload or "startDate" in payload:
            corrected = resolve_spoken_date(spoken)
            if corrected is not None and corrected.value is not None:
                if payload.get("dueDate") != corrected.value.isoformat():
                    payload["dueDate"] = corrected.value.isoformat()
                    changed = True
        if payload.get("priority"):
            corrected_priority = priority_value(spoken)
            if corrected_priority and corrected_priority != payload["priority"]:
                payload["priority"] = corrected_priority
                changed = True

        carried.append({
            "action_type": draft.action_type,
            "payload": payload,
            "target_id": target_id,
            "target_type": draft.target_entity_type,
            "snapshot": snapshot,
            "confidence": float(draft.confidence),
            "risk_level": draft.risk_level,
            "required_evidence": list(draft.required_evidence or []),
            "warnings": list(draft.warnings or []),
            "missing": missing_fields(
                action_type, payload, has_target=target_id is not None
            ),
        })

    if not changed:
        return False

    _attach(command, carried)
    command.provider_metadata = {
        **(command.provider_metadata or {}),
        "correctedFrom": str(pending.id),
    }
    close(db, pending, reason="corrected", successor=command)
    logger.info("voice proposal %s corrected by %s", pending.id, command.id)
    return True


def _attach(command: VoiceAnalysis, carried: list[dict]) -> None:
    from uuid import uuid4

    for index, item in enumerate(carried):
        command.action_drafts.append(VoiceActionDraft(
            voice_analysis_id=command.id,
            client_action_id=f"c{index + 1}-{uuid4().hex[:12]}",
            sequence=index,
            action_type=item["action_type"],
            target_entity_type=item.get("target_type")
            or ("TASK" if item["target_id"] else None),
            target_entity_id=item["target_id"],
            extracted_payload=item["payload"],
            target_snapshot=item["snapshot"],
            confidence=item["confidence"],
            missing_fields=item["missing"],
            warnings=item["warnings"],
            risk_level=item["risk_level"],
            required_evidence=item["required_evidence"],
        ))


def _resolve_task(
    spoken: str, result: ConstructionVoiceResult, tasks: list[Task]
) -> Task | None:
    if not tasks:
        return None
    positional = match_by_position(spoken, tasks)
    if positional is not None:
        return positional
    if result.detected_task.task_id:
        return next(
            (task for task in tasks if task.id == result.detected_task.task_id), None
        )
    reference = (
        result.query.task_reference or result.detected_task.task_title or spoken
    )
    outcome = match_task(reference, tasks)
    if outcome.is_resolved and outcome.confidence >= FOLLOW_UP_CONFIDENCE:
        return next(
            (task for task in tasks if task.id == outcome.resolved_task_id), None
        )
    return None


def _is_positional_only(spoken: str) -> bool:
    from app.services.voice_task_matcher import task_position

    return task_position(spoken) is not None and len(spoken.split()) <= 4
