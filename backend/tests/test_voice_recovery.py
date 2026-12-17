import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.database import engine
from app.models.enums import ProjectStatus, UserStatus, VoiceAnalysisStatus
from app.models.project import Project
from app.models.user import User
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.report_document import ReportDocument, ReportSection, ReportBlock
from app.schemas.site_report import VoiceReportDraftRequest, SiteReportUpdate
from app.schemas.voice_command import VoiceUpdateSaveRequest
from app.services import voice_dialogue
from app.api.voice import save_voice_update, create_site_report_draft_from_voice, cancel_voice_command
from tests.office_roles import with_office_role
from tests.test_voice_conversation import result


@pytest.fixture()
def world():
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    user = with_office_role(db, User(full_name="Recovery engineer", email=f"recovery-{uuid4()}@test.local",
                                     hashed_password="x", status=UserStatus.ACTIVE), "project_manager")
    db.add(user)
    db.flush()
    project = Project(name="Recovery independent project", location="Nablus", status=ProjectStatus.ACTIVE,
                      owner_id=user.id, project_manager_id=user.id, company_id=None)
    db.add(project)
    db.flush()
    command = VoiceAnalysis(project_id=project.id, user_id=user.id,
        raw_transcript="We completed first-floor electrical work.",
        normalized_transcript="We completed first-floor electrical work.",
        structured_result=result(summary="Electrical complete").model_dump(mode="json", by_alias=True),
        provider_metadata={"explicitConversation": True}, status=VoiceAnalysisStatus.COMPLETED)
    db.add(command)
    db.commit()
    try:
        yield db, user, command
    finally:
        db.close()
        transaction.rollback()
        connection.close()


def document(text, language):
    return ReportDocument(language=language, direction="rtl" if language == "ar" else "ltr",
        title="Site report" if language == "en" else "تقرير موقع",
        sections=[ReportSection(heading="Observations", blocks=[ReportBlock(type="paragraph", text=text, source_references=[text])])])


@pytest.mark.parametrize("spoken,language", [
    ("خلصنا كهرباء الطابق الأول", "en"),
    ("We completed first-floor electrical work.", "ar"),
    ("خلصنا electrical installations بالطابق الأول، 12 m conduits", "en"),
])
def test_report_choice_uses_accumulated_facts_and_independent_language(world, spoken, language):
    db, user, command = world
    command.raw_transcript = command.normalized_transcript = spoken
    with patch("app.services.adaptive_report_planner.plan_report", side_effect=document) as planner, \
         patch("app.ai.construction_analysis_service.ConstructionVoiceAnalysisService.analyze") as analyze:
        asyncio.run(voice_dialogue.reply(db, command, user, text="Make it a report", output_language=language, request_id="request-report"))
    planner.assert_called_once_with(spoken + "\nMake it a report", language)
    analyze.assert_not_called()
    assert command.structured_result["reportDocument"]["language"] == language
    assert spoken in command.normalized_transcript
    assert not command.is_saved_update
    db.expire_all()
    restored = voice_dialogue.session_command(db, command.id, user)
    assert restored.provider_metadata["reportIntent"] is True
    assert restored.provider_metadata["messages"][-2]["text"] == "Make it a report"


def test_report_button_and_more_details_preserve_previous_observations(world):
    db, user, command = world
    first = command.raw_transcript
    detail = "Also mention that material delivery was delayed."
    with patch("app.services.adaptive_report_planner.plan_report", side_effect=document) as planner, \
         patch("app.ai.construction_analysis_service.ConstructionVoiceAnalysisService.analyze", return_value=result(summary="Delivery delayed")) as analyze:
        asyncio.run(voice_dialogue.reply(db, command, user, text="Create Site Report", action="CREATE_SITE_REPORT_DRAFT", request_id="report-button"))
        asyncio.run(voice_dialogue.reply(db, command, user, text=detail, request_id="detail-request"))
    assert first in command.normalized_transcript and detail in command.normalized_transcript
    assert planner.call_args.args == (first + "\n" + detail, "en")
    analyze.assert_not_called()
    assert command.provider_metadata["conversationId"] == str(command.id)


def test_issue_button_reuses_facts_without_extraction(world):
    db, user, command = world
    command.raw_transcript = command.normalized_transcript = "Materials did not arrive and work is delayed."
    with patch("app.ai.construction_analysis_service.ConstructionVoiceAnalysisService.analyze") as analyze:
        asyncio.run(voice_dialogue.reply(db, command, user, text="Create Issue", action="CREATE_ISSUE", request_id="issue-button"))
    analyze.assert_not_called()
    assert command.action_drafts[0].action_type == "CREATE_ISSUE"
    assert "Materials did not arrive" in command.action_drafts[0].extracted_payload["description"]
    assert command.status == VoiceAnalysisStatus.READY_FOR_CONFIRMATION


def test_cancellation_expiry_and_owner_isolation(world):
    db, user, command = world
    stranger = User(id=uuid4(), status=UserStatus.ACTIVE)
    with patch("app.services.voice_command_service.user_has_project_access", return_value=True):
        with pytest.raises(HTTPException) as denied:
            voice_dialogue.session_command(db, command.id, stranger)
        assert denied.value.status_code == 403
    command.updated_at = datetime.now(timezone.utc) - timedelta(days=1)
    with pytest.raises(HTTPException) as expired:
        voice_dialogue.session_command(db, command.id, user)
    assert expired.value.status_code == 410
    command.updated_at = datetime.now(timezone.utc)
    cancel_voice_command(command.id, db=db, current_user=user)
    with pytest.raises(HTTPException) as cancelled:
        voice_dialogue.session_command(db, command.id, user)
    assert cancelled.value.status_code == 410


def test_unauthorized_suggestions_and_forged_button_are_rejected(world):
    db, user, command = world
    with patch("app.services.voice_command_service.available_capabilities", return_value=[]):
        voice_dialogue.decorate(db, command, user)
        assert "CREATE_ISSUE" not in command.provider_metadata["offeredActions"]
        with pytest.raises(HTTPException) as denied:
            asyncio.run(voice_dialogue.reply(db, command, user, text="Create Issue", action="CREATE_ISSUE"))
        assert denied.value.status_code == 403


def test_report_draft_edit_submit_and_word_download_on_independent_project(world):
    from app.api.site_reports import update_site_report_draft, download_site_report_word
    from tests.test_site_report_independent import response_bytes
    from docx import Document
    from io import BytesIO
    db, user, command = world
    with patch("app.services.adaptive_report_planner.plan_report", side_effect=document):
        asyncio.run(voice_dialogue.reply(db, command, user, text="Make it a report", request_id="full-report"))
    asyncio.run(save_voice_update(command.id, VoiceUpdateSaveRequest(transcript=command.normalized_transcript,
        category="PROGRESS_UPDATE", row_version=command.row_version), db=db, current_user=user))
    with patch("app.api.voice.plan_report") as planner:
        report = create_site_report_draft_from_voice(command.id, VoiceReportDraftRequest(
            idempotency_key="recovery-report", output_language="en"), db=db, current_user=user)
    planner.assert_not_called()
    assert report.review_status == "draft"
    assert report.template_snapshot["companyId"] is None
    edited = dict(report.structured_data["reportDocument"])
    edited["title"] = "Reviewed electrical report"
    report = update_site_report_draft(report.id, SiteReportUpdate(
        report_document=ReportDocument.model_validate(edited), review_status="submitted"), db=db, current_user=user)
    assert report.review_status == "submitted"
    output = download_site_report_word(report.id, db=db, current_user=user)
    content = Document(BytesIO(response_bytes(output)))
    assert "Reviewed electrical report" in "\n".join(p.text for p in content.paragraphs)


def test_duplicate_report_reply_does_not_call_model_twice(world):
    db, user, command = world
    with patch("app.services.adaptive_report_planner.plan_report", side_effect=document) as planner:
        for _ in range(2):
            asyncio.run(voice_dialogue.reply(db, command, user, text="Make it a report", request_id="same-request"))
    assert planner.call_count == 1


def test_report_request_can_also_add_new_facts(world):
    db, user, command = world
    with patch("app.services.adaptive_report_planner.plan_report", side_effect=document) as planner:
        asyncio.run(voice_dialogue.reply(db, command, user,
            text="Make it a report. Material delivery was delayed.", request_id="report-with-detail"))
    source = planner.call_args.args[0]
    assert "first-floor electrical" in source
    assert "Material delivery was delayed" in source


def test_spoken_followup_uses_same_session_after_transcription(world):
    from app.api.ai import _process_analysis
    from types import SimpleNamespace
    db, user, command = world
    child = VoiceAnalysis(project_id=command.project_id, user_id=user.id, status=VoiceAnalysisStatus.UPLOADED,
        provider_metadata={"replyTo": str(command.id), "outputLanguage": "ar"})
    db.add(child)
    db.commit()
    with patch("app.api.ai.TranscriptionService.transcribe", return_value=SimpleNamespace(transcript="Make it a report", language="en", model="mock")), \
         patch("app.services.adaptive_report_planner.plan_report", side_effect=document):
        asyncio.run(_process_analysis(db, child, user, "voice.webm", "audio/webm", b"mock-audio"))
    assert child.status == VoiceAnalysisStatus.COMPLETED
    assert command.structured_result["reportDocument"]["language"] == "ar"
    assert "first-floor" in command.normalized_transcript
    assert "transcription" in command.provider_metadata["latencyMs"]


def test_task_clarification_switch_and_confirmation(world):
    from app.models.task import Task
    from app.api.voice import confirm_voice_command, execute_voice_command
    from app.schemas.voice_command import VoiceConfirmRequest, VoiceExecuteRequest, VoiceDraftUpdate
    from app.services.voice_command_service import update_draft
    db, user, command = world
    tasks = [Task(project_id=command.project_id, created_by_id=user.id, name=f"Electrical {i}",
                  task_code=f"EL-{i}", review_required=False) for i in range(2)]
    db.add_all(tasks)
    command.structured_result = result(summary="Work progress", progress={"mentioned": True, "percentage": 50, "confidence": 1}).model_dump(mode="json", by_alias=True)
    db.commit()
    asyncio.run(voice_dialogue.reply(db, command, user, text="Update Task", action="UPDATE_TASK_PROGRESS", request_id="task-button"))
    assert command.status == VoiceAnalysisStatus.NEEDS_CLARIFICATION
    asyncio.run(voice_dialogue.reply(db, command, user, text=str(tasks[0].id), request_id="select-task"))
    draft = command.action_drafts[0]
    assert draft.target_entity_id == tasks[0].id
    update_draft(db, command=command, draft=draft, user=user, update=VoiceDraftUpdate(
        target_id=tasks[1].id, payload={"progressPercentage": 50}, selected_for_execution=True, row_version=command.row_version))
    assert float(tasks[1].progress_percentage) == 0
    confirmed = confirm_voice_command(command.id, VoiceConfirmRequest(selected_draft_ids=[draft.id], row_version=command.row_version), db=db, current_user=user)
    execute_voice_command(command.id, VoiceExecuteRequest(row_version=confirmed.row_version), db=db, current_user=user)
    db.refresh(tasks[1])
    assert float(tasks[1].progress_percentage) == 50
    assert float(tasks[0].progress_percentage) == 0


def test_explicit_new_conversation_does_not_reuse_pending_request(world):
    from app.services.voice_command_service import interpret_command
    db, user, command = world
    with patch("app.services.voice_conversation_service.find_open_request") as pending, \
         patch("app.services.voice_conversation_service.find_correctable_request") as correctable:
        command.status = VoiceAnalysisStatus.ANALYZING
        interpret_command(db, command=command, user=user, result=result(request_kind="STATEMENT"))
    pending.assert_not_called()
    correctable.assert_not_called()


def test_a_typed_message_runs_the_assistant_without_transcription(world, monkeypatch):
    from app.api.voice import create_text_command
    from app.core.config import settings
    from app.schemas.voice_command import VoiceTextMessageCreate

    db, user, _ = world
    monkeypatch.setattr(settings, "VOICE_FEATURE_ENABLED", True)
    project_id = db.query(Project.id).filter(Project.owner_id == user.id).scalar()
    text = "بدي أعمل تقرير موقع، اليوم صبينا بلاطة الطابق الثاني"
    with patch("app.ai.transcription_service.TranscriptionService.transcribe") as transcribe, \
         patch("app.ai.construction_analysis_service.ConstructionVoiceAnalysisService.analyze",
               return_value=result(summary="Slab poured")), \
         patch("app.services.adaptive_report_planner.plan_report", side_effect=document):
        command = asyncio.run(create_text_command(
            VoiceTextMessageCreate(projectId=project_id, text=text, outputLanguage="ar",
                                   idempotencyKey="typed-message-1"),
            db=db, current_user=user,
        ))
    transcribe.assert_not_called()
    assert command.raw_transcript == text
    assert command.detected_language == "ar"
    assert command.retention_policy == "NO_AUDIO_TYPED_MESSAGE"
    assert command.audio_attachment_id is None
    assert command.status != VoiceAnalysisStatus.FAILED
    assert (command.structured_result or {}).get("reportDocument", {}).get("language") == "ar"
