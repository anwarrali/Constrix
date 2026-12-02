"""Explicit, durable dialogue on the existing VoiceAnalysis JSON state.

Audio remains one attachment per recording; follow-ups address the owning
command. No process-local session and no new database are required.
"""
from datetime import datetime, timedelta, timezone
import re
from time import perf_counter

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.models.enums import VoiceAnalysisStatus
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.voice_analysis import ConstructionVoiceResult
from app.services.voice_analysis_authorization import can_create_voice_analysis
from app.services.voice_language import reply_language


def session_command(db, command_id, user, project_id=None):
    from app.services.voice_command_service import assert_command_access
    command = db.get(VoiceAnalysis, command_id)
    if command is None:
        raise HTTPException(404, "Conversation not found")
    assert_command_access(db, command, user, owner_only=True)
    if project_id is not None and command.project_id != project_id:
        raise HTTPException(403, "Conversation belongs to another project")
    if command.status in {VoiceAnalysisStatus.CANCELLED, VoiceAnalysisStatus.EXECUTED,
                          VoiceAnalysisStatus.PARTIALLY_EXECUTED}:
        raise HTTPException(410, "Conversation closed. Start a new conversation.")
    active = command.updated_at or command.created_at
    if active and active < datetime.now(timezone.utc) - timedelta(minutes=settings.VOICE_CONVERSATION_WINDOW_MINUTES):
        raise HTTPException(410, "Conversation expired. Start a new conversation; your earlier observations remain in history.")
    return command


def allowed_actions(db, command, user):
    from app.services.voice_command_service import available_capabilities
    allowed = []
    capabilities = {item.action.value for item in available_capabilities(db, user=user, project_id=command.project_id)}
    for action in ("CREATE_SITE_REPORT_DRAFT", "CREATE_ISSUE", "UPDATE_TASK_PROGRESS"):
        if action in capabilities:
            allowed.append(action)
    if getattr(user, "status", None) and can_create_voice_analysis(db, user, command.project_id, None):
        allowed.append("SAVE_VOICE_UPDATE")
    return allowed


def report_requested(text):
    return bool(re.search(r"\b(?:make|create|generate|prepare|draft|write)\b.{0,35}\breport\b|(?:اعمل|اعملي|جهز|جهزي|اكتب|بدي|بدّي|انشئ|أنشئ).{0,25}تقرير", text, re.I))


def decorate(db, command, user, *, user_text=None):
    """Expose authorized next steps and persist visible messages after every turn."""
    metadata = dict(command.provider_metadata or {})
    if user_text is None and metadata.get("replyInProgress"):
        return
    metadata.pop("replyInProgress", None)
    structured = command.structured_result or {}
    actions = allowed_actions(db, command, user)
    # Rank problems ahead of progress, retaining the report handoff for both.
    if structured.get("problems") and "CREATE_ISSUE" in actions:
        actions.remove("CREATE_ISSUE")
        actions.insert(0, "CREATE_ISSUE")
    elif not structured.get("problems") and "CREATE_ISSUE" in actions:
        actions.remove("CREATE_ISSUE")
    messages = list(metadata.get("messages") or [])
    if user_text:
        messages.append({"role": "user", "text": user_text})
    elif not messages and command.raw_transcript:
        messages.append({"role": "user", "text": command.raw_transcript})
    answer = (structured.get("answer") or {}).get("text") or structured.get("summary")
    if answer and (not messages or messages[-1].get("text") != answer):
        messages.append({"role": "assistant", "text": answer})
    command.provider_metadata = {**metadata, "conversationId": str(command.id),
                                 "offeredActions": actions, "messages": messages[-100:]}


def mark_report_intent(db, command, user):
    if "CREATE_SITE_REPORT_DRAFT" not in allowed_actions(db, command, user):
        raise HTTPException(403, "You cannot create a site report for this project")
    from app.services.adaptive_report_planner import plan_report
    transcript = command.normalized_transcript or command.raw_transcript or ""
    output_language = (command.provider_metadata or {}).get("outputLanguage", "en")
    document = plan_report(transcript, output_language)
    command.action_drafts.clear()
    command.clarifications.clear()
    command.status = VoiceAnalysisStatus.COMPLETED
    language = reply_language(command.raw_transcript, command.detected_language)
    text = "مسودة التقرير جاهزة للمراجعة. يمكنك إضافة تفاصيل أو تصحيحها قبل الحفظ." if language.startswith("ar") else "Your report draft is ready for review. You can add details or corrections before saving."
    command.provider_metadata = {**(command.provider_metadata or {}), "reportIntent": True}
    command.structured_result = {**(command.structured_result or {}), "reportDocument": document.model_dump(mode="json"), "answer": {
        "text": text, "language": language, "topic": "REPORT_DRAFT", "textEn": text, "textAr": text}}


async def reply(db, command, user, *, text, action=None, output_language="en", request_id=None, row_version=None):
    """Buttons reuse extracted facts; free text goes through existing interpretation."""
    from app.ai.construction_analysis_service import ConstructionVoiceAnalysisService
    from app.services.voice_command_service import answer_clarification, interpret_command, assert_version
    from app.services.voice_context_builder import VoiceContextBuilder
    from app.services import rbac

    # Serialize competing tabs/audio replies on the existing command row.
    db.flush()
    db.refresh(command, with_for_update=True)
    session_command(db, command.id, user)
    metadata = dict(command.provider_metadata or {})
    if request_id and request_id in metadata.get("replyRequests", []):
        return command
    if row_version is not None:
        assert_version(command, row_version)
    clean = text.strip()
    if not clean:
        raise HTTPException(422, "Say or type a reply")
    original = command.normalized_transcript or command.raw_transcript or ""
    if len(original) + len(clean) > 20000:
        raise HTTPException(422, "Conversation is full. Save your observations and start a new conversation.")
    started = perf_counter()
    if not metadata.get("messages") and original:
        metadata["messages"] = [{"role": "user", "text": original}]
    command.provider_metadata = {**metadata, "explicitConversation": True, "outputLanguage": output_language,
                                 "replyInProgress": True}
    if action and action not in allowed_actions(db, command, user):
        raise HTTPException(403, "This action is not available for you on this project")
    if (action == "CREATE_SITE_REPORT_DRAFT" or report_requested(clean)) and metadata.get("reportPreviewEnabled", True):
        # A spoken request can also carry new facts ("make a report; delivery
        # was delayed"). Only a structured button is purely an intent token.
        if action is None:
            command.raw_transcript = command.normalized_transcript = original + "\n" + clean
        await run_in_threadpool(mark_report_intent, db, command, user)
    elif action in {"CREATE_ISSUE", "UPDATE_TASK_PROGRESS"}:
        payload = {"title": original[:160], "description": original} if action == "CREATE_ISSUE" else {}
        if action == "UPDATE_TASK_PROGRESS":
            percentage = ((command.structured_result or {}).get("progress") or {}).get("percentage")
            if percentage is not None:
                payload["progressPercentage"] = percentage
        values = dict(command.structured_result or {})
        values.pop("answer", None)
        values.pop("reportDocument", None)
        command.provider_metadata = {**command.provider_metadata, "reportIntent": False, "actionChoice": action}
        values.update(requestKind="ACTION", suggestedActions=[{"type": action, "payload": payload, "confidence": 1, "reason": "Explicit user choice"}])
        result = ConstructionVoiceResult.model_validate(values)
        command.action_drafts.clear()
        command.clarifications.clear()
        command.status = VoiceAnalysisStatus.ANALYZING
        interpret_command(db, command=command, result=result, user=user)
        command.provider_metadata = {key: value for key, value in command.provider_metadata.items() if key != "actionChoice"}
    elif metadata.get("reportIntent"):
        combined = original + "\n" + clean
        command.raw_transcript = command.normalized_transcript = combined
        await run_in_threadpool(mark_report_intent, db, command, user)
    else:
        pending = next((q for q in command.clarifications if not q.answer_text), None)
        # Field answers retain the existing target, payload and validation.
        correcting = bool(re.search(r"\b(?:actually|instead|correction)\b|قصدي|بدل", clean, re.I))
        if pending and pending.voice_action_draft_id and not correcting and command.status == VoiceAnalysisStatus.NEEDS_CLARIFICATION:
            needs_analysis = answer_clarification(db, command=command, clarification=pending, answer=clean, user=user)
            if not needs_analysis:
                decorate(db, command, user, user_text=clean)
                command.provider_metadata = {**command.provider_metadata, "replyRequests": (metadata.get("replyRequests", []) + [request_id])[-100:]}
                db.commit()
                return command
        combined = original + "\n" + clean
        context = VoiceContextBuilder().build(db, user=user, project_id=command.project_id,
                                             task_id=command.task_id, pending=command, pending_open_question=True)
        result = await run_in_threadpool(ConstructionVoiceAnalysisService().analyze,
            transcript=combined, user_role=rbac.role_label_for(db, user),
            authorized_tasks=context["tasks"], application_context=context)
        command.raw_transcript = combined
        command.normalized_transcript = combined
        command.action_drafts.clear()
        command.clarifications.clear()
        command.status = VoiceAnalysisStatus.ANALYZING
        command.structured_result = result.model_dump(mode="json", by_alias=True, exclude_none=True)
        interpret_command(db, command=command, result=result, user=user)
        # A model summary must never replace the engineer's accumulated facts.
        command.normalized_transcript = combined
    command.row_version += 1
    decorate(db, command, user, user_text=clean)
    command.provider_metadata = {**command.provider_metadata,
        "replyRequests": (metadata.get("replyRequests", []) + [request_id])[-100:],
        "replyLatencyMs": round((perf_counter() - started) * 1000)}
    db.commit()
    db.refresh(command)
    return command
