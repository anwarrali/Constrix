from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import re
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import user_has_project_access
from app.models.enums import TaskStatus, UserStatus, VoiceAnalysisStatus
from app.models.task import Task
from app.models.user import User
from app.models.voice_action import VoiceActionDraft, VoiceClarification
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.voice_analysis import (
    ConstructionVoiceResult,
    SuggestedActionType,
    VoiceIntent,
    VoiceQueryTopic,
    VoiceRequestKind,
)
from app.schemas.voice_command import VoiceDraftUpdate
from app.ai.action_payload_contract import ACTION_CONTRACTS
from app.ai.response_composer import VoiceResponseComposer
from app.services.audit_service import record_audit
from app.services.voice_analysis_authorization import authorized_voice_tasks
from app.services.voice_action_policy import action_risk
from app.services.voice_action_requirements import (
    TARGET_ISSUE,
    TARGET_TASK,
    apply_answer,
    describe_understood,
    issue_status_value,
    missing_fields,
    priority_value,
    prompt_for,
)
from app.services import voice_conversation_service
from app.models.issue import Issue
from app.services.voice_capabilities import (
    ISSUES,
    REPORTS,
    TASKS,
    available_capabilities,
    capability_for,
    is_available,
)
from app.services.voice_dates import describe_date
from app.services.voice_entity_resolution import (
    Person,
    assignable_people,
    authorized_issues,
    match_issue,
    match_people,
    named_person_reference,
    project_owner,
    project_people,
    resolve_date_field,
    resolve_recipients,
)
from app.services.voice_language import reply_language
from app.services.voice_query_service import (
    VoiceAnswer,
    answer_query,
    project_snapshot,
)
from app.services.voice_router import VoiceRoute, needs_progress_draft, route_request
from app.services.voice_task_matcher import (
    MAX_CANDIDATES,
    TaskMatch,
    match_by_position,
    match_task,
)


logger = logging.getLogger(__name__)

CLARIFICATION_TTL = timedelta(minutes=30)


ALLOWED_TRANSITIONS: dict[VoiceAnalysisStatus, set[VoiceAnalysisStatus]] = {
    VoiceAnalysisStatus.UPLOADED: {
        VoiceAnalysisStatus.TRANSCRIBING,
        VoiceAnalysisStatus.CANCELLED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.TRANSCRIBING: {
        VoiceAnalysisStatus.TRANSCRIBED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.TRANSCRIBED: {
        VoiceAnalysisStatus.ANALYZING,
        VoiceAnalysisStatus.CANCELLED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.ANALYZING: {
        VoiceAnalysisStatus.NEEDS_CLARIFICATION,
        VoiceAnalysisStatus.READY_FOR_CONFIRMATION,
        VoiceAnalysisStatus.COMPLETED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.NEEDS_CLARIFICATION: {
        VoiceAnalysisStatus.READY_FOR_CONFIRMATION,
        VoiceAnalysisStatus.COMPLETED,
        VoiceAnalysisStatus.CANCELLED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.READY_FOR_CONFIRMATION: {
        VoiceAnalysisStatus.CONFIRMED,
        VoiceAnalysisStatus.CANCELLED,
    },
    VoiceAnalysisStatus.COMPLETED: {
        VoiceAnalysisStatus.CONFIRMED,
        VoiceAnalysisStatus.CANCELLED,
    },
    VoiceAnalysisStatus.CONFIRMED: {
        VoiceAnalysisStatus.EXECUTING,
        VoiceAnalysisStatus.CANCELLED,
    },
    VoiceAnalysisStatus.EXECUTING: {
        VoiceAnalysisStatus.EXECUTED,
        VoiceAnalysisStatus.PARTIALLY_EXECUTED,
        VoiceAnalysisStatus.FAILED,
    },
    VoiceAnalysisStatus.FAILED: {
        VoiceAnalysisStatus.UPLOADED,
        VoiceAnalysisStatus.CANCELLED,
    },
}


def transition(command: VoiceAnalysis, target: VoiceAnalysisStatus) -> None:
    if command.status == target:
        return
    if target not in ALLOWED_TRANSITIONS.get(command.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Voice command cannot transition from {command.status.value} to {target.value}",
        )
    command.status = target
    command.row_version += 1


def assert_command_access(
    db: Session, command: VoiceAnalysis, user: User, *, owner_only: bool = False
) -> None:
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=403, detail="An active account is required")
    if not user_has_project_access(db, user, command.project_id):
        raise HTTPException(status_code=403, detail="Voice command project is not accessible")
    if owner_only and command.user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the initiating user may change this command")
    if not owner_only and command.user_id != user.id:
        from app.services.voice_analysis_authorization import can_view_voice_analysis
        if not can_view_voice_analysis(db, user, command):
            raise HTTPException(status_code=403, detail="Voice command is not accessible")


def assert_version(command: VoiceAnalysis, expected: int) -> None:
    if command.row_version != expected:
        raise HTTPException(
            status_code=409,
            detail="Voice command changed. Refresh and confirm the current draft.",
        )


def spoken_task_reference(
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    suggestion=None,
) -> str:
    parts: list[str] = []
    if suggestion is not None:
        payload = suggestion.payload_dict()
        parts.extend(
            str(payload[key])
            for key in ("title", "location", "note", "content", "description")
            if payload.get(key)
        )
    if result.detected_task.task_title:
        parts.insert(0, result.detected_task.task_title)
    if result.location and result.location.text:
        parts.append(result.location.text)
    if result.discipline and result.discipline.value:
        parts.append(str(result.discipline.value))
    if not parts:
        parts.append(command.raw_transcript or result.summary or "")
    return " ".join(part for part in parts if part)[:1000]


def interpret_command(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    prefetched_report=None,
) -> None:
    language = reply_language(
        command.raw_transcript or command.normalized_transcript,
        command.detected_language or result.detected_language,
    )
    try:
        from app.services.voice_dialogue import allowed_actions, mark_report_intent, report_requested
        wants_report = report_requested(command.raw_transcript or "") or any(
            action.type == SuggestedActionType.CREATE_SITE_REPORT_DRAFT for action in result.suggested_actions
        )
        if wants_report and (command.provider_metadata or {}).get("explicitConversation") and (command.provider_metadata or {}).get("reportPreviewEnabled", True) and "CREATE_SITE_REPORT_DRAFT" in allowed_actions(db, command, user):
            mark_report_intent(db, command, user, prefetched=prefetched_report)
            return
        _route_command(db, command=command, result=result, user=user)
    finally:
        language = str(
            (command.provider_metadata or {}).get("replyLanguage") or language
        )
        ensure_visible_state(command, language=language, reason="interpretation")
        from app.services.voice_dialogue import decorate
        decorate(db, command, user)
        command.normalized_transcript = command.raw_transcript or command.normalized_transcript


def _route_command(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
) -> None:
    command.normalized_transcript = (
        result.normalized_transcript or result.summary
    ).strip()

    decision = route_request(result)
    language = reply_language(
        command.raw_transcript or command.normalized_transcript,
        command.detected_language or result.detected_language,
    )
    command.provider_metadata = {
        **(command.provider_metadata or {}),
        "route": decision.route.value,
        "routeReason": decision.reason,
        "replyLanguage": language,
    }

    def continue_language(earlier: VoiceAnalysis | None) -> str:
        return str(
            (getattr(earlier, "provider_metadata", None) or {}).get("replyLanguage")
            or language
        )

    spoken = command.raw_transcript or command.normalized_transcript or ""

    correctable = None if (command.provider_metadata or {}).get("explicitConversation") else voice_conversation_service.find_correctable_request(
        db, user=user, project_id=command.project_id, exclude_id=command.id,
    )
    if correctable is not None and voice_conversation_service.is_correction(
        spoken, result
    ):
        tasks = authorized_voice_tasks(db, user, command.project_id)
        db.flush()
        if voice_conversation_service.apply_correction(
            db, command=command, result=result, user=user, pending=correctable,
            tasks=tasks,
        ):
            language = continue_language(correctable)
            command.provider_metadata = {
                **(command.provider_metadata or {}),
                "route": VoiceRoute.ACTION.value,
                "routeReason": "corrected the proposal already under review",
                "replyLanguage": language,
            }
            _finish_action_drafts(
                db, command=command, candidates=tasks, language=language,
                ranked={}, options={}, result=result, user=user,
            )
            return

    pending = None if (command.provider_metadata or {}).get("explicitConversation") else voice_conversation_service.find_open_request(
        db, user=user, project_id=command.project_id, exclude_id=command.id,
    )
    answers_pending = False
    if pending is not None:
        answers_pending = voice_conversation_service.is_possible_answer(result)
        if not answers_pending:
            answers_pending = voice_conversation_service.continues_pending(
                result,
                pending,
                authorized_voice_tasks(db, user, command.project_id),
                spoken,
            )
    if pending is not None and answers_pending:
        tasks = authorized_voice_tasks(db, user, command.project_id)
        db.flush()
        if voice_conversation_service.merge_followup(
            db, command=command, result=result, user=user, pending=pending,
            tasks=tasks,
        ):
            language = continue_language(pending)
            command.provider_metadata = {
                **(command.provider_metadata or {}),
                "route": VoiceRoute.ACTION.value,
                "routeReason": "answered the question asked a moment ago",
                "replyLanguage": language,
            }
            _finish_action_drafts(
                db, command=command, candidates=tasks, language=language,
                ranked={}, options={}, result=result, user=user,
            )
            return

    if decision.route == VoiceRoute.ANSWER:
        if _answer_question(db, command=command, result=result, user=user,
                            topic=decision.topic, language=language,
                            pending=pending):
            return
        _finish_unanswerable(db, command=command, result=result, language=language)
        return

    if result.request_kind == VoiceRequestKind.STATEMENT:
        if _raise_contradiction(db, command=command, result=result, user=user,
                                language=language):
            return

    if decision.route == VoiceRoute.CLARIFICATION:
        blocked = capability_for(result.blocked_capability) if result.blocked_capability else None
        if blocked is not None and not is_available(
            db, user=user, project_id=command.project_id, capability=blocked
        ):
            _refuse_capability(
                db, command=command, capability=blocked, language=language,
            )
            return
        _ask_neutral_clarification(db, command=command, result=result,
                                   user=user, language=language, pending=pending)
        return

    build_action_drafts(
        db, command=command, result=result, user=user,
        synthesize_progress=needs_progress_draft(result),
        language=language,
    )
    if pending is not None and command.action_drafts:
        voice_conversation_service.close(
            db, pending, reason="superseded", successor=command,
        )


def renders_something(command: VoiceAnalysis) -> bool:
    if any(not item.answer_text for item in command.clarifications):
        return True
    if command.action_drafts and not any(
        draft.missing_fields for draft in command.action_drafts
    ):
        return True
    answer = (command.structured_result or {}).get("answer") or {}
    return bool(str(answer.get("text") or "").strip())


def ensure_visible_state(
    command: VoiceAnalysis, *, language: str, reason: str = "unclassified"
) -> None:
    if renders_something(command):
        return
    logger.warning(
        "voice command %s produced no renderable state (%s); using the fallback reply",
        command.id, reason,
    )
    arabic = "ما قدرت أكمل معالجة طلبك. ممكن تحكيلي مرة تانية شو بدك؟"
    english = "I could not finish that. Could you tell me again what you need?"
    _record_answer(command, VoiceAnswer(
        topic="UNRESOLVED",
        text_en=english,
        text_ar=arabic,
        data={},
        language=language,
        spoken_text=arabic if language.startswith("ar") else english,
    ))


def _record_answer(command: VoiceAnalysis, answer: VoiceAnswer) -> None:
    command.structured_result = {
        **(command.structured_result or {}),
        "answer": answer.as_dict(),
    }


def _answer_question(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    topic: VoiceQueryTopic,
    language: str = "en",
    pending: VoiceAnalysis | None = None,
) -> bool:
    tasks = authorized_voice_tasks(db, user, command.project_id)
    answer = answer_query(
        db,
        user=user,
        project_id=command.project_id,
        query=result.query.model_copy(update={"topic": topic}),
        tasks=tasks,
        spoken=command.raw_transcript,
    )
    if answer is None:
        return False

    if not answer.is_answered:
        db.flush()
        command.clarifications.append(VoiceClarification(
            sequence=len(command.clarifications) + 1,
            field_path="query.taskId",
            question_ar="أي مهمة تقصد؟",
            question_en="Which task do you mean?",
            expected_answer_type="TASK_SELECTION",
            options=[match.as_option() for match in answer.candidates[:MAX_CANDIDATES]],
        ))
        _record_answer(command, replace(answer, language=language))
        transition(command, VoiceAnalysisStatus.NEEDS_CLARIFICATION)
        return True

    phrased = _phrase_answer(
        db, command=command, answer=answer, tasks=tasks, language=language,
    )
    reminder = _pending_reminder(pending, language)
    if reminder:
        phrased = replace(
            phrased, spoken_text=f"{phrased.spoken_text} {reminder}".strip()
        )
    _record_answer(command, phrased)
    transition(command, VoiceAnalysisStatus.COMPLETED)
    return True


def _pending_reminder(pending: VoiceAnalysis | None, language: str) -> str:
    if pending is None:
        return ""
    outstanding = [
        item for item in pending.clarifications if not item.answer_text
    ]
    if not outstanding:
        return ""
    question = outstanding[0]
    if language.startswith("ar"):
        return f"وبالنسبة للطلب السابق، لسه بحاجة أعرف: {question.question_ar}"
    return f"On your earlier request, I still need to know: {question.question_en}"


def _phrase_answer(
    db: Session,
    *,
    command: VoiceAnalysis,
    answer: VoiceAnswer,
    tasks: list[Task],
    language: str,
) -> VoiceAnswer:
    composer = VoiceResponseComposer()
    template = answer.text_for(language)
    if not composer.available:
        return replace(answer, language=language, spoken_text=template)
    facts = {
        **project_snapshot(db, project_id=command.project_id, tasks=tasks),
        "whatTheyAskedAbout": answer.data,
    }
    spoken = composer.compose_answer(
        spoken=command.raw_transcript or command.normalized_transcript or "",
        facts=facts,
        language=language,
        fallback=template,
    )
    return replace(answer, language=language, spoken_text=spoken)


def _finish_unanswerable(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    language: str = "en",
) -> None:
    answer = VoiceAnswer(
        topic="UNANSWERED",
        text_en=(
            "I understood the question but could not find that information in "
            "this project."
        ),
        text_ar="فهمت سؤالك بس ما لقيت هالمعلومة في هذا المشروع.",
        data={"summary": result.summary},
        language=language,
    )
    _record_answer(command, replace(answer, spoken_text=answer.text_for(language)))
    db.flush()
    transition(command, VoiceAnalysisStatus.COMPLETED)


NEUTRAL_QUESTION = "intent"


def _ask_neutral_clarification(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User | None = None,
    language: str = "en",
    pending: VoiceAnalysis | None = None,
) -> None:
    db.flush()
    understood: dict[str, object] = {}
    if result.summary:
        understood["what they told me"] = result.summary
    problems = [problem.description for problem in result.problems if problem.description]
    if problems:
        understood["problems they mentioned"] = problems
    if result.materials:
        understood["materials they mentioned"] = [
            item.name for item in result.materials if item.name
        ]

    options: list[str] = []
    if user is not None:
        preferred = (
            (ISSUES, REPORTS, TASKS) if (problems or result.materials)
            else (TASKS, ISSUES, REPORTS)
        )
        holds = [
            capability
            for capability in available_capabilities(
                db, user=user, project_id=command.project_id
            )
            if capability.category in preferred
        ]
        options = [
            capability.purpose
            for category in preferred
            for capability in holds
            if capability.category == category
        ][:3]

    asked_before = pending is not None and any(
        item.field_path == NEUTRAL_QUESTION for item in pending.clarifications
    )
    repeated = asked_before or any(
        item.answer_text for item in command.clarifications
    )
    if language.startswith("ar"):
        question_ar = (
            "تمام، سمعتك. بس شو بدك أعمل بهالمعلومة؟"
            if repeated
            else "حفظت ملاحظاتك في المحادثة. اختر الإجراء المناسب أو تابع وصف ما حدث."
        )
        question_en = "What would you like me to do about it?"
    else:
        question_ar = "شو بدك أعمل بهالمعلومة؟"
        question_en = (
            "I heard you. What would you like me to do about it?"
            if repeated
            else "I have your observations. Choose a suggested action or keep describing what happened."
        )

    composer = VoiceResponseComposer()
    if composer.available and understood:
        phrased = composer.compose_clarification(
            spoken=command.raw_transcript or command.normalized_transcript or "",
            understood=understood,
            missing="what they would like you to do about it",
            language=language,
            fallback=question_ar if language.startswith("ar") else question_en,
            options=options,
        )
        if language.startswith("ar"):
            question_ar = phrased
        else:
            question_en = phrased

    command.clarifications.append(VoiceClarification(
        sequence=len(command.clarifications) + 1,
        field_path="intent",
        question_ar=question_ar,
        question_en=question_en,
        expected_answer_type="TEXT",
        options=[],
    ))
    _record_answer(command, VoiceAnswer(
        topic="UNCLASSIFIED",
        text_en=question_en,
        text_ar=question_ar,
        data={"summary": result.summary},
        language=language,
        spoken_text=question_ar if language.startswith("ar") else question_en,
    ))
    transition(command, VoiceAnalysisStatus.NEEDS_CLARIFICATION)
    if pending is not None and not voice_conversation_service.outstanding_drafts(
        pending
    ):
        voice_conversation_service.close(
            db, pending, reason="superseded", successor=command,
        )


def _raise_contradiction(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    language: str = "en",
) -> bool:
    tasks = authorized_voice_tasks(db, user, command.project_id)
    outcome = match_task(
        spoken_task_reference(command, result), tasks, limit=MAX_CANDIDATES
    )
    if not outcome.is_resolved:
        return False
    task = next((item for item in tasks if item.id == outcome.resolved_task_id), None)
    if task is None:
        return False

    stated_blocked = any(
        intent in {VoiceIntent.PAUSE_TASK, VoiceIntent.REPORT_TASK_BLOCKER}
        for intent in result.detected_intents
    )
    recorded_done = task.status == TaskStatus.DONE or float(task.progress_percentage or 0) == 100
    if not (stated_blocked and recorded_done):
        return False

    status_word = getattr(task.status, "value", str(task.status))
    label = f"{task.task_code} — {task.name}" if task.task_code else task.name
    db.flush()
    command.clarifications.append(VoiceClarification(
        sequence=len(command.clarifications) + 1,
        field_path="statement.contradiction",
        question_ar=(
            f"{label} مسجّلة حالياً كمكتملة بنسبة "
            f"{float(task.progress_percentage or 0):g}%. "
            "أنت ذكرت أنها متوقفة. هل تقصد أنها توقفت رغم تسجيلها كمكتملة؟"
        ),
        question_en=(
            f"{label} is currently recorded as {status_word} at "
            f"{float(task.progress_percentage or 0):g}%. You said it is stopped. "
            "Did you mean it stopped despite being recorded complete?"
        ),
        expected_answer_type="TEXT",
        options=[],
    ))
    contradiction = command.clarifications[-1]
    _record_answer(command, VoiceAnswer(
        topic="STATEMENT_CONTRADICTION",
        text_en=contradiction.question_en,
        text_ar=contradiction.question_ar,
        data={
            "taskId": str(task.id),
            "recordedStatus": status_word,
            "recordedProgress": float(task.progress_percentage or 0),
        },
        language=language,
        spoken_text=(
            contradiction.question_ar
            if language.startswith("ar")
            else contradiction.question_en
        ),
    ))
    transition(command, VoiceAnalysisStatus.NEEDS_CLARIFICATION)
    return True


def build_action_drafts(
    db: Session,
    *,
    command: VoiceAnalysis,
    result: ConstructionVoiceResult,
    user: User,
    synthesize_progress: bool = False,
    language: str = "en",
) -> None:
    command.normalized_transcript = (
        result.normalized_transcript or result.summary
    ).strip()
    candidates = authorized_voice_tasks(db, user, command.project_id)
    candidate_ids = {task.id for task in candidates}
    suggestions = list(result.suggested_actions)
    if synthesize_progress and not suggestions:
        from app.schemas.voice_analysis import SuggestedAction

        suggestions = [SuggestedAction(
            type=SuggestedActionType.UPDATE_TASK_PROGRESS,
            target_id=command.task_id or result.detected_task.task_id,
            reason="Progress stated in the recording",
            payload={"progressPercentage": float(result.progress.percentage)},
            confidence=float(result.progress.confidence or 0.5),
        )]

    draft_candidates: dict[str, list[TaskMatch]] = {}
    option_lists: dict[str, list[dict]] = {}
    refused: list = []
    spoken = command.raw_transcript or command.normalized_transcript or ""

    for index, suggestion in enumerate(suggestions):
        capability = capability_for(suggestion.type)
        if capability is None:
            continue
        if not is_available(
            db, user=user, project_id=command.project_id, capability=capability
        ):
            refused.append(capability)
            continue

        client_action_id = suggestion.client_action_id or f"a{index + 1}-{uuid4().hex[:12]}"
        warnings: list[str] = list(suggestion.warnings)
        task = None
        issue_id = None

        if capability.needs_issue:
            issues = authorized_issues(db, project_id=command.project_id)
            issue_id, issue_options = _resolve_issue_target(
                suggestion, result, spoken, issues
            )
            if issue_id is None and issue_options:
                option_lists[client_action_id] = [
                    match.as_option() for match in issue_options
                ]
        else:
            target_id = command.task_id or suggestion.target_id
            if target_id not in candidate_ids:
                target_id = None
            task = db.get(Task, target_id) if target_id else None
            if capability.needs_task and task is None:
                outcome = match_task(
                    spoken_task_reference(command, result, suggestion), candidates
                )
                if outcome.is_resolved:
                    task = db.get(Task, outcome.resolved_task_id)
                    if outcome.confidence < 0.75:
                        warnings.append(
                            "Task identified from your description. Confirm it is the one you meant."
                        )
                else:
                    positioned = match_by_position(spoken, candidates)
                    if positioned is not None:
                        task = positioned
                    else:
                        draft_candidates[client_action_id] = outcome.candidates

        payload, field_options, field_warnings = _resolve_payload_fields(
            db,
            command=command,
            user=user,
            capability=capability,
            payload=suggestion.payload_dict(),
            spoken=spoken,
            language=language,
        )
        warnings.extend(field_warnings)
        option_lists.setdefault(client_action_id, []).extend(field_options)

        if float(suggestion.confidence) < settings.VOICE_MIN_EXECUTION_CONFIDENCE:
            warnings.append("Low AI confidence: review or edit this action before confirmation.")
        if (
            suggestion.type == SuggestedActionType.UPDATE_TASK_PROGRESS
            and result.progress.approximate
        ):
            warnings.append(
                "Percentage inferred from your wording, not stated directly. "
                "Confirm or edit it."
            )
        snapshot = None
        if task:
            snapshot = {
                "taskId": str(task.id),
                "status": task.status.value,
                "progressPercentage": float(task.progress_percentage or 0),
                "updatedAt": task.updated_at.isoformat(),
            }
        configured_evidence: list[str] = []
        evidence_policy = task.voice_evidence_requirements if task else {}
        minimum_photos = int((evidence_policy or {}).get("minimumPhotos") or 0)
        if minimum_photos:
            configured_evidence.append(f"PHOTO:{minimum_photos}")
        configured_evidence.extend(
            f"VIEW:{str(view).upper()}" for view in (evidence_policy or {}).get("views", [])
        )
        target_id = issue_id if capability.needs_issue else (task.id if task else None)
        missing = missing_fields(
            suggestion.type, payload, has_target=target_id is not None
        )
        command.action_drafts.append(VoiceActionDraft(
            voice_analysis_id=command.id,
            client_action_id=client_action_id,
            sequence=index,
            action_type=suggestion.type.value,
            target_entity_type=(
                "ISSUE" if capability.needs_issue and target_id else
                "TASK" if task else None
            ),
            target_entity_id=target_id,
            extracted_payload=payload,
            target_snapshot=snapshot,
            confidence=float(suggestion.confidence),
            missing_fields=missing,
            warnings=warnings,
            risk_level=action_risk(suggestion.type).value,
            required_evidence=configured_evidence,
        ))
    if refused and not command.action_drafts:
        _refuse_capability(db, command=command, capability=refused[0], language=language)
        return
    _finish_action_drafts(
        db, command=command, candidates=candidates, language=language,
        ranked=draft_candidates, options=option_lists, result=result, user=user,
    )


def _resolve_issue_target(suggestion, result, spoken: str, issues: list):
    proposed = suggestion.target_id
    if proposed is not None:
        match = next((item for item in issues if item.id == proposed), None)
        if match is not None:
            return match.id, []
    reference = result.query.task_reference or spoken
    return match_issue(reference, issues)


def _resolve_payload_fields(
    db: Session,
    *,
    command: VoiceAnalysis,
    user: User,
    capability,
    payload: dict,
    spoken: str,
    language: str,
) -> tuple[dict, list[dict], list[str]]:
    resolved = dict(payload)
    options: list[dict] = []
    warnings: list[str] = []

    resolved.pop("confirmDeletion", None)

    if (command.provider_metadata or {}).get("actionChoice") != capability.action.value and _echoes_the_request(resolved.get("title"), spoken):
        resolved.pop("title", None)
        resolved.pop("description", None)

    allowed = ACTION_CONTRACTS[capability.action].allowed
    for key in ("dueDate", "startDate"):
        if key not in allowed:
            continue
        spoken_value = resolved.get(key)
        if not spoken_value and key != "dueDate":
            continue
        found = resolve_date_field(
            spoken_value,
            fallback_text=spoken if key == "dueDate" else None,
            today=_today(),
        )
        if found is None:
            resolved.pop(key, None)
            continue
        if found.is_resolved:
            resolved[key] = found.value.isoformat()
            if str(spoken_value or "") != resolved[key]:
                warnings.append(
                    f"Understood \"{found.spoken}\" as "
                    f"{describe_date(found.value, language=language)}."
                )
        else:
            resolved.pop(key, None)
            options.extend(
                {
                    "value": option.isoformat(),
                    "label": describe_date(option, language=language),
                }
                for option in found.options
            )

    if resolved.get("priority"):
        matched = priority_value(str(resolved["priority"]))
        if matched:
            resolved["priority"] = matched
        else:
            resolved.pop("priority", None)
    if resolved.get("issueStatus"):
        matched = issue_status_value(str(resolved["issueStatus"]))
        if matched:
            resolved["issueStatus"] = matched
        else:
            resolved.pop("issueStatus", None)

    if capability.action == SuggestedActionType.SEND_OWNER_UPDATE:
        owner = project_owner(db, command.project_id)
        if owner is not None:
            resolved["recipientIds"] = [str(owner.user_id)]
    for key in ("recipientIds", "assigneeIds"):
        if key not in _PEOPLE_FIELDS_BY_ACTION.get(capability.action, ()):
            continue
        if key == "assigneeIds":
            team = assignable_people(db, project_id=command.project_id)
        else:
            team = project_people(
                db, project_id=command.project_id, exclude_user_id=None
            )
            owner = project_owner(db, command.project_id)
            if owner is not None and not any(
                person.user_id == owner.user_id for person in team
            ):
                team = [*team, owner]
        known = {str(person.user_id) for person in team}
        valid = [
            str(value) for value in resolved.get(key) or []
            if str(value) in known
        ]
        if valid:
            resolved[key] = valid
            continue
        resolved.pop(key, None)
        matched = [
            person for person in match_people(spoken, team)
            if person.user_id != user.id
        ]
        if len(matched) == 1:
            resolved[key] = [str(matched[0].user_id)]
        elif matched:
            options.extend(person.as_option() for person in matched[:MAX_CANDIDATES])
        else:
            options.extend(
                person.as_option()
                for person in team
                if person.user_id != user.id
            )
    return resolved, options, warnings


_PEOPLE_FIELDS_BY_ACTION = {
    SuggestedActionType.SEND_PROJECT_MESSAGE: ("recipientIds",),
    SuggestedActionType.SEND_OWNER_UPDATE: ("recipientIds",),
    SuggestedActionType.UPDATE_TASK_ASSIGNMENT: ("assigneeIds",),
    SuggestedActionType.ASSIGN_ISSUE: ("assigneeIds",),
    SuggestedActionType.CREATE_ISSUE: ("recipientIds",),
}


def _echoes_the_request(title, spoken: str) -> bool:
    from app.services.voice_task_matcher import normalize

    text = normalize(str(title or ""))
    heard = normalize(spoken)
    if not text or not heard:
        return False
    return text == heard or (len(heard.split()) <= 6 and heard.startswith(text))


def _today():
    return datetime.now(timezone.utc).date()


def _refuse_capability(
    db: Session, *, command: VoiceAnalysis, capability, language: str
) -> None:
    arabic = f"ما عندك صلاحية {_PURPOSE_AR.get(capability.action, 'تعمل هذا التعديل')}."
    english = f"You do not have permission to {capability.purpose}."
    _record_answer(command, VoiceAnswer(
        topic="NOT_PERMITTED",
        text_en=english,
        text_ar=arabic,
        data={},
        language=language,
        spoken_text=arabic if language.startswith("ar") else english,
    ))
    db.flush()
    transition(command, VoiceAnalysisStatus.COMPLETED)


_PURPOSE_AR: dict[SuggestedActionType, str] = {
    SuggestedActionType.CREATE_PROJECT: "تنشئ مشاريع",
    SuggestedActionType.CREATE_TASK: "تنشئ مهام",
    SuggestedActionType.START_TASK: "تبدأ المهام",
    SuggestedActionType.UPDATE_TASK_PROGRESS: "تحدّث نسبة إنجاز المهام",
    SuggestedActionType.UPDATE_TASK_SCHEDULE: "تعدّل مواعيد المهام",
    SuggestedActionType.UPDATE_TASK_ASSIGNMENT: "تغيّر المسؤول عن المهام",
    SuggestedActionType.UPDATE_TASK_PRIORITY: "تغيّر أولوية المهام",
    SuggestedActionType.UPDATE_TASK_DETAILS: "تعدّل تفاصيل المهام",
    SuggestedActionType.DELETE_TASK: "تحذف المهام",
    SuggestedActionType.SUBMIT_TASK_FOR_REVIEW: "ترسل المهام للمراجعة",
    SuggestedActionType.CREATE_ISSUE: "تسجّل مشاكل",
    SuggestedActionType.UPDATE_ISSUE_STATUS: "تغيّر حالة المشاكل",
    SuggestedActionType.ASSIGN_ISSUE: "تغيّر المسؤول عن المشاكل",
    SuggestedActionType.CREATE_FIELD_SUBMISSION: "تسجّل تقارير ميدانية",
    SuggestedActionType.ADD_TASK_NOTE: "تضيف ملاحظات على المهام",
    SuggestedActionType.CREATE_SITE_REPORT_DRAFT: "ترفع تقارير موقع",
    SuggestedActionType.CREATE_TASK_MESSAGE: "تكتب رسائل على المهام",
    SuggestedActionType.PREPARE_CONSULTANT_REVIEW: "تسجّل قرارات المراجعة",
    SuggestedActionType.CREATE_DESIGN_CHANGE_REPORT: "تسجّل تغييرات التصميم",
    SuggestedActionType.SEND_PROJECT_MESSAGE: "تبعت رسائل على المشروع",
    SuggestedActionType.SEND_OWNER_UPDATE: "تبعت رسائل لصاحب المشروع",
    SuggestedActionType.CREATE_COST_CLAIM: "تسجّل مصاريف أو مطالبات تكلفة على المشروع",
    SuggestedActionType.UPDATE_PROJECT_BUDGET: "تعدّل ميزانية المشروع",
}


def _finish_action_drafts(
    db: Session,
    *,
    command: VoiceAnalysis,
    candidates: list[Task],
    language: str,
    ranked: dict[str, list[TaskMatch]],
    options: dict[str, list[dict]] | None = None,
    result: ConstructionVoiceResult | None = None,
    user: User | None = None,
) -> None:
    db.flush()
    if not command.action_drafts:
        if result is not None:
            _ask_neutral_clarification(
                db, command=command, result=result, user=user, language=language,
            )
            return
    create_target_clarifications(
        db, command, candidates=candidates, ranked=ranked, options=options,
        language=language, spoken=command.raw_transcript,
    )
    complete = bool(command.action_drafts) and not any(
        draft.missing_fields for draft in command.action_drafts
    )
    if complete:
        _record_review_summary(db, command, language=language)
    else:
        _record_pending_question(command, language=language)
    transition(
        command,
        VoiceAnalysisStatus.READY_FOR_CONFIRMATION
        if complete
        else VoiceAnalysisStatus.NEEDS_CLARIFICATION,
    )


def _record_review_summary(
    db: Session, command: VoiceAnalysis, *, language: str
) -> None:
    described: list[dict] = []
    for draft in command.action_drafts:
        try:
            action_type = SuggestedActionType(draft.action_type)
        except ValueError:  # pragma: no cover — an action type we no longer ship
            continue
        task_label = None
        if draft.target_entity_id:
            target = db.get(Task, draft.target_entity_id)
            if target is not None:
                task_label = (
                    f"{target.task_code} — {target.name}"
                    if target.task_code
                    else target.name
                )
        described.append(describe_understood(
            action_type,
            dict(draft.user_edited_payload or draft.extracted_payload or {}),
            task_label=task_label,
        ))
    if not described:
        return
    arabic = language.startswith("ar")
    fallback_ar = "تمام، جهّزت التعديل. راجعه وأكّده."
    fallback_en = "Ready — have a look at this and confirm it."
    sentence = fallback_ar if arabic else fallback_en
    _record_answer(command, VoiceAnswer(
        topic="REVIEW",
        text_en=fallback_en if arabic else sentence,
        text_ar=sentence if arabic else fallback_ar,
        data={},
        language=language,
        spoken_text=sentence,
    ))


def _record_pending_question(command: VoiceAnalysis, *, language: str) -> None:
    unanswered = [item for item in command.clarifications if not item.answer_text]
    if not unanswered:
        return
    question = unanswered[0]
    _record_answer(command, VoiceAnswer(
        topic="CLARIFICATION",
        text_en=question.question_en,
        text_ar=question.question_ar,
        data={},
        language=language,
        spoken_text=(
            question.question_ar
            if language.startswith("ar")
            else question.question_en
        ),
    ))


def create_target_clarifications(
    db: Session,
    command: VoiceAnalysis,
    *,
    candidates: list[Task] | None = None,
    ranked: dict[str, list[TaskMatch]] | None = None,
    options: dict[str, list[dict]] | None = None,
    language: str = "en",
    spoken: str | None = None,
) -> None:
    composer = None
    sequence = len(command.clarifications)
    heard = spoken or command.raw_transcript or command.normalized_transcript or ""
    asked = {
        (item.voice_action_draft_id, item.field_path)
        for item in command.clarifications
        if not item.answer_text
    }

    for draft in command.action_drafts:
        payload = dict(draft.user_edited_payload or draft.extracted_payload or {})
        try:
            action_type = SuggestedActionType(draft.action_type)
        except ValueError:  # pragma: no cover — an action type we no longer ship
            continue
        for path in list(draft.missing_fields):
            prompt = prompt_for(path)
            if prompt is None or (draft.id, path) in asked:
                continue

            choices = _field_options(
                db,
                command=command,
                draft=draft,
                path=path,
                prompt=prompt,
                ranked=ranked,
                resolved=options,
                candidates=candidates,
            )
            question_ar, question_en = _phrase_question(
                composer,
                action_type=action_type,
                payload=payload,
                prompt=prompt,
                heard=heard,
                language=language,
                labels=[
                    str(item["label"]) for item in choices if item.get("label")
                ],
                task_label=_target_label(db, draft),
            )
            note_ar, note_en = _unresolved_person_note(path, heard, choices)
            if note_ar:
                question_ar = f"{note_ar} {question_ar}".strip()
                question_en = f"{note_en} {question_en}".strip()
            sequence += 1
            command.clarifications.append(VoiceClarification(
                voice_action_draft_id=draft.id,
                sequence=sequence,
                field_path=path,
                question_ar=question_ar,
                question_en=question_en,
                expected_answer_type=prompt.answer_type,
                options=choices[:MAX_CANDIDATES],
            ))
            break


_PERSON_PATHS = frozenset({"payload.assignee", "payload.recipients"})


def _unresolved_person_note(
    path: str, heard: str, choices: list[dict]
) -> tuple[str, str]:
    if path not in _PERSON_PATHS:
        return "", ""
    name = named_person_reference(heard)
    if not name:
        return "", ""
    available = [
        Person(item["value"], str(item.get("label") or ""), str(item.get("role") or ""))
        for item in choices
        if item.get("value") is not None
    ]
    if match_people(name, available):
        return "", ""
    if path == "payload.assignee":
        return (
            f"ما لقيت حدا اسمه «{name}» ضمن أعضاء المشروع اللي بيقدروا يستلموا هاي المهمة.",
            f"I could not find anyone called \"{name}\" among the project members "
            "who can take this task.",
        )
    return (
        f"ما لقيت حدا اسمه «{name}» ضمن أعضاء المشروع.",
        f"I could not find anyone called \"{name}\" on this project.",
    )


def _field_options(
    db: Session,
    *,
    command: VoiceAnalysis,
    draft: VoiceActionDraft,
    path: str,
    prompt,
    ranked: dict[str, list[TaskMatch]] | None,
    resolved: dict[str, list[dict]] | None,
    candidates: list[Task] | None,
) -> list[dict]:
    supplied = [
        item for item in (resolved or {}).get(draft.client_action_id, [])
        if _option_fits(path, item)
    ]
    if supplied:
        return supplied
    if path == TARGET_TASK:
        shortlist = (ranked or {}).get(draft.client_action_id)
        if shortlist is None:
            shortlist = match_task(
                command.normalized_transcript or command.raw_transcript,
                list(candidates or []),
            ).candidates
        return [match.as_option() for match in shortlist[:MAX_CANDIDATES]]
    if path == TARGET_ISSUE:
        return [
            {"value": str(issue.id), "label": issue.title,
             "status": str(getattr(issue.status, "value", issue.status))}
            for issue in authorized_issues(db, project_id=command.project_id)[
                :MAX_CANDIDATES
            ]
        ]
    if prompt.answer_type == "NUMBER":
        return [
            {"value": 25, "label": "25%"},
            {"value": 50, "label": "50%"},
            {"value": 75, "label": "75%"},
            {"value": 100, "label": "100%"},
        ]
    if path in {"payload.recipients", "payload.assignee"}:
        people = (
            assignable_people(db, project_id=command.project_id)
            if path == "payload.assignee"
            else project_people(
                db, project_id=command.project_id, exclude_user_id=command.user_id
            )
        )
        return [person.as_option() for person in people[:MAX_CANDIDATES]]
    if path == "payload.priority":
        return [
            {"value": "low", "label": "Low"},
            {"value": "medium", "label": "Medium"},
            {"value": "high", "label": "High"},
            {"value": "critical", "label": "Critical"},
        ]
    if path == "payload.issueStatus":
        return [
            {"value": "in_progress", "label": "In progress"},
            {"value": "resolved", "label": "Resolved"},
            {"value": "closed", "label": "Closed"},
            {"value": "open", "label": "Reopen"},
        ]
    return []


def _option_fits(path: str, option: dict) -> bool:
    value = str(option.get("value") or "")
    if path == "payload.dueDate":
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))
    if path in {"payload.recipients", "payload.assignee"}:
        return "role" in option
    if path == TARGET_ISSUE:
        return "status" in option and "score" in option
    return False


def _target_label(db: Session, draft: VoiceActionDraft) -> str | None:
    if not draft.target_entity_id or draft.target_entity_type != "TASK":
        return None
    target = db.get(Task, draft.target_entity_id)
    if target is None:
        return None
    return f"{target.task_code} — {target.name}" if target.task_code else target.name


def _phrase_question(
    composer: VoiceResponseComposer | None,
    *,
    action_type: SuggestedActionType,
    payload: dict,
    prompt,
    heard: str,
    language: str,
    labels: list[str],
    task_label: str | None,
) -> tuple[str, str]:
    question_ar = prompt.question_ar
    question_en = prompt.question_en
    if composer is None or not composer.available:
        return question_ar, question_en
    phrased = composer.compose_clarification(
        spoken=heard,
        understood=describe_understood(action_type, payload, task_label=task_label),
        missing=prompt.description,
        language=language,
        fallback=question_ar if language.startswith("ar") else question_en,
        options=labels,
    )
    if language.startswith("ar"):
        return phrased, question_en
    return question_ar, phrased


def update_draft(
    db: Session,
    *,
    command: VoiceAnalysis,
    draft: VoiceActionDraft,
    update: VoiceDraftUpdate,
    user: User,
) -> VoiceActionDraft:
    assert_command_access(db, command, user, owner_only=True)
    assert_version(command, update.row_version)
    if command.status not in {
        VoiceAnalysisStatus.NEEDS_CLARIFICATION,
        VoiceAnalysisStatus.READY_FOR_CONFIRMATION,
    }:
        raise HTTPException(status_code=409, detail="This draft is no longer editable")
    if draft.voice_analysis_id != command.id:
        raise HTTPException(status_code=404, detail="Draft action not found")
    capability = capability_for(draft.action_type)
    if update.target_id and capability is not None and capability.needs_issue:
        on_project = db.query(Issue.id).filter(
            Issue.id == update.target_id, Issue.project_id == command.project_id,
        ).first()
        if on_project is None:
            raise HTTPException(status_code=422, detail="Selected issue is not an issue on this project")
        draft.target_entity_type = "ISSUE"
        draft.target_entity_id = update.target_id
    elif update.target_id:
        allowed = {task.id for task in authorized_voice_tasks(db, user, command.project_id)}
        if update.target_id not in allowed:
            raise HTTPException(status_code=422, detail="Selected task is outside the allowed task list")
        task = db.get(Task, update.target_id)
        draft.target_entity_type = "TASK"
        draft.target_entity_id = task.id
        draft.target_snapshot = {
            "taskId": str(task.id),
            "status": task.status.value,
            "progressPercentage": float(task.progress_percentage or 0),
            "updatedAt": task.updated_at.isoformat(),
        }
    draft.user_edited_payload = dict(update.payload)
    draft.selected_for_execution = update.selected_for_execution
    draft.missing_fields = missing_fields(
        SuggestedActionType(draft.action_type),
        dict(draft.user_edited_payload or draft.extracted_payload or {}),
        has_target=draft.target_entity_id is not None,
    )
    command.row_version += 1
    if all(not item.missing_fields for item in command.action_drafts):
        if command.status == VoiceAnalysisStatus.NEEDS_CLARIFICATION:
            transition(command, VoiceAnalysisStatus.READY_FOR_CONFIRMATION)
    record_audit(
        db,
        actor_id=user.id,
        action="voice_draft_edited",
        entity_type="voice_analysis",
        entity_id=command.id,
        project_id=command.project_id,
        details={"draft_id": draft.id, "action_type": draft.action_type},
    )
    db.commit()
    db.refresh(draft)
    return draft


def answer_clarification(
    db: Session,
    *,
    command: VoiceAnalysis,
    clarification: VoiceClarification,
    answer: str,
    user: User,
) -> bool:
    assert_command_access(db, command, user, owner_only=True)
    last_activity = command.updated_at or command.created_at
    if last_activity and last_activity < datetime.now(timezone.utc) - CLARIFICATION_TTL:
        transition(command, VoiceAnalysisStatus.CANCELLED)
        db.commit()
        raise HTTPException(
            status_code=410,
            detail="This clarification expired. Start a new voice request; no action was applied.",
        )
    if command.status != VoiceAnalysisStatus.NEEDS_CLARIFICATION:
        raise HTTPException(status_code=409, detail="This command is not waiting for clarification")
    if clarification.voice_analysis_id != command.id or clarification.answer_text:
        raise HTTPException(status_code=409, detail="Clarification is unavailable or already answered")
    clean = answer.strip()
    if not clean:
        raise HTTPException(status_code=422, detail="Please say or type an answer.")

    language = str(
        (command.provider_metadata or {}).get("replyLanguage")
        or reply_language(command.raw_transcript, command.detected_language)
    )
    candidates = authorized_voice_tasks(db, user, command.project_id)
    draft = (
        db.get(VoiceActionDraft, clarification.voice_action_draft_id)
        if clarification.voice_action_draft_id
        else None
    )

    unresolved = False
    if clarification.expected_answer_type == "TASK_SELECTION":
        task = _selected_task(clean, candidates, language=language)
        if draft is not None:
            draft.target_entity_type = "TASK"
            draft.target_entity_id = task.id
            draft.target_snapshot = {
                "taskId": str(task.id),
                "status": task.status.value,
                "progressPercentage": float(task.progress_percentage or 0),
                "updatedAt": task.updated_at.isoformat(),
            }
        elif clarification.field_path == "query.taskId":
            _answer_after_selection(
                db, command=command, user=user, task=task, language=language,
                tasks=candidates,
            )
    elif clarification.expected_answer_type == "NUMBER":
        progress = _spoken_number(clean)
        if progress is None or not 0 <= progress <= 100:
            raise HTTPException(
                status_code=422,
                detail=(
                    "بدي نسبة بين 0 و100، مثلاً 50."
                    if language.startswith("ar")
                    else "Give me a percentage between 0 and 100 — 50, for example."
                ),
            )
        if draft is not None:
            draft.user_edited_payload = {
                **dict(draft.user_edited_payload or draft.extracted_payload or {}),
                "progressPercentage": progress,
            }
    elif clarification.expected_answer_type == "ISSUE_SELECTION" and draft is not None:
        issues = authorized_issues(db, project_id=command.project_id)
        issue_id, _ = match_issue(clean, issues)
        if issue_id is None:
            try:
                chosen = UUID(clean)
            except ValueError:
                chosen = None
            issue_id = next(
                (item.id for item in issues if item.id == chosen), None
            )
        if issue_id is None:
            unresolved = True
        else:
            draft.target_entity_type = "ISSUE"
            draft.target_entity_id = issue_id
    elif clarification.expected_answer_type == "DATE" and draft is not None:
        found = resolve_date_field(clean, today=_today())
        if found is None or not found.is_resolved:
            unresolved = True
        else:
            draft.user_edited_payload = {
                **dict(draft.user_edited_payload or draft.extracted_payload or {}),
                "dueDate": found.value.isoformat(),
            }
    elif (
        clarification.expected_answer_type == "PERSON_SELECTION"
        and draft is not None
    ):
        chosen = _resolved_people(
            db, command=command, user=user, answer=clean,
            path=clarification.field_path,
        )
        if not chosen:
            unresolved = True
        else:
            key = (
                "assigneeIds"
                if clarification.field_path == "payload.assignee"
                else "recipientIds"
            )
            draft.user_edited_payload = {
                **dict(draft.user_edited_payload or draft.extracted_payload or {}),
                key: [str(person.user_id) for person in chosen],
            }
    elif clarification.field_path == "payload.recipients" and draft is not None:
        chosen = _resolved_people(db, command=command, user=user, answer=clean)
        if not chosen:
            unresolved = True
        else:
            draft.user_edited_payload = {
                **dict(draft.user_edited_payload or draft.extracted_payload or {}),
                "recipientIds": [str(person.user_id) for person in chosen],
            }
    elif draft is not None and prompt_for(clarification.field_path) is not None:
        draft.user_edited_payload = apply_answer(
            clarification.field_path,
            dict(draft.user_edited_payload or draft.extracted_payload or {}),
            clean,
        )

    if draft is not None:
        draft.missing_fields = missing_fields(
            SuggestedActionType(draft.action_type),
            dict(draft.user_edited_payload or draft.extracted_payload or {}),
            has_target=draft.target_entity_id is not None,
        )

    clarification.answer_text = clean
    clarification.answer_source = "TEXT"
    clarification.answered_at = datetime.now(timezone.utc)
    command.row_version += 1

    outstanding = [item for item in command.action_drafts if item.missing_fields]
    if outstanding:
        create_target_clarifications(
            db, command, candidates=candidates, language=language,
        )
        _record_pending_question(command, language=language)
    elif command.action_drafts:
        _record_review_summary(db, command, language=language)
        transition(command, VoiceAnalysisStatus.READY_FOR_CONFIRMATION)

    needs_interpretation = unresolved or (draft is None and not command.action_drafts)

    record_audit(
        db,
        actor_id=user.id,
        action="voice_clarification_answered",
        entity_type="voice_analysis",
        entity_id=command.id,
        project_id=command.project_id,
        details={
            "clarification_id": clarification.id,
            "field_path": clarification.field_path,
            "needs_interpretation": needs_interpretation,
        },
    )
    if not needs_interpretation:
        ensure_visible_state(command, language=language, reason="clarification")
    db.commit()
    return needs_interpretation


def _selected_task(answer: str, candidates: list[Task], *, language: str) -> Task:
    try:
        chosen = UUID(answer)
    except ValueError:
        chosen = None
    if chosen is not None:
        task = next((item for item in candidates if item.id == chosen), None)
        if task is None:
            raise HTTPException(status_code=422, detail="Selected task is not available")
        return task

    positioned = match_by_position(answer, candidates)
    if positioned is not None:
        return positioned
    outcome = match_task(answer, candidates)
    if outcome.is_resolved:
        task = next(
            (item for item in candidates if item.id == outcome.resolved_task_id), None
        )
        if task is not None:
            return task
    raise HTTPException(
        status_code=422,
        detail=(
            "ما عرفت أي مهمة تقصد. احكيلي اسمها أو رقمها."
            if language.startswith("ar")
            else "I could not tell which task that is. Tell me its name or its number."
        ),
    )


def _resolved_people(
    db: Session, *, command: VoiceAnalysis, user: User, answer: str,
    path: str = "payload.recipients",
) -> list:
    if path == "payload.assignee":
        matched = match_people(
            answer, assignable_people(db, project_id=command.project_id)
        )
    else:
        matched = resolve_recipients(
            db, project_id=command.project_id, speaker_id=user.id, spoken=answer,
        )
    return matched if len(matched) == 1 else []


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _spoken_number(answer: str) -> float | None:
    text = answer.translate(_ARABIC_DIGITS).replace("%", " ").replace("٪", " ")
    found = re.search(r"\d+(?:\.\d+)?", text)
    return float(found.group()) if found else None


def _answer_after_selection(
    db: Session,
    *,
    command: VoiceAnalysis,
    user: User,
    task: Task,
    language: str,
    tasks: list[Task],
) -> None:
    stored = (command.structured_result or {}).get("answer") or {}
    topic = stored.get("topic")
    if not topic:
        return
    try:
        query_topic = VoiceQueryTopic(topic)
    except ValueError:
        return
    from app.schemas.voice_analysis import DetectedQuery

    answer = answer_query(
        db,
        user=user,
        project_id=command.project_id,
        query=DetectedQuery(
            topic=query_topic,
            task_reference=f"{task.task_code or ''} {task.name}".strip(),
        ),
        tasks=tasks,
        spoken=command.raw_transcript,
    )
    if answer is None or not answer.is_answered:
        return
    _record_answer(
        command,
        _phrase_answer(
            db, command=command, answer=answer, tasks=tasks, language=language
        ),
    )
    transition(command, VoiceAnalysisStatus.COMPLETED)
