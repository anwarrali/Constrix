"""Endpoint regressions for Site Reports on projects with no company."""

import asyncio
import json
from datetime import date
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from docx import Document
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.site_reports import (
    download_site_report_word,
    get_active_site_report_template,
    replace_active_site_report_template,
    submit_site_report,
    update_site_report_draft,
)
from app.api.voice import create_site_report_draft_from_voice
from app.db.database import SessionLocal
from app.models.enums import ProjectStatus, UserStatus
from app.models.project import Project
from app.models.site_report import SiteReport
from app.models.user import User
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.site_report import (
    SiteReportTemplateUpdate, SiteReportUpdate, VoiceReportDraftRequest,
)
from app.schemas.report_document import ReportBlock, ReportDocument, ReportSection
from tests.office_roles import with_office_role


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:  # pragma: no cover - only without a database
        session.close()
        pytest.skip("database is not reachable")
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def independent_world(db):
    suffix = uuid4().hex[:10]
    manager = with_office_role(
        db,
        User(
            full_name="Independent PM",
            email=f"independent-pm-{suffix}@test.local",
            hashed_password="x",
            status=UserStatus.ACTIVE,
        ),
        "project_manager",
    )
    outsider = with_office_role(
        db,
        User(
            full_name="Outside Engineer",
            email=f"outside-engineer-{suffix}@test.local",
            hashed_password="x",
            status=UserStatus.ACTIVE,
        ),
        "engineer",
    )
    db.add_all([manager, outsider])
    db.flush()
    project = Project(
        name=f"Independent Project {suffix}",
        location="Nablus",
        status=ProjectStatus.ACTIVE,
        owner_id=manager.id,
        project_manager_id=manager.id,
        company_id=None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    yield {"project": project, "manager": manager, "outsider": outsider}

    db.rollback()
    params = {"project": project.id, "users": [manager.id, outsider.id]}
    for statement in (
        "DELETE FROM domain_events WHERE project_id = :project",
        "DELETE FROM notifications WHERE project_id = :project OR user_id = ANY(:users)",
        "DELETE FROM audit_logs WHERE project_id = :project OR actor_id = ANY(:users)",
        "DELETE FROM site_reports WHERE project_id = :project",
        "DELETE FROM voice_analyses WHERE project_id = :project",
        "DELETE FROM project_members WHERE project_id = :project OR user_id = ANY(:users)",
        "DELETE FROM projects WHERE id = :project",
        "DELETE FROM users WHERE id = ANY(:users)",
    ):
        db.execute(text(statement), params)
    db.commit()


def create_report(db, world, *, review_status="draft") -> SiteReport:
    return asyncio.run(submit_site_report(
        project_id=str(world["project"].id),
        report_date=date.today().isoformat(),
        content="Electrical installation completed on the first floor.",
        report_type="site_report",
        title="Daily Site Report",
        task_id=None,
        site_visit_id=None,
        weather_conditions=None,
        workers_count=8,
        equipment=None,
        work_completed="First-floor electrical installation",
        work_in_progress="Second-floor conduits",
        delays="Conduits not delivered",
        issues_summary=None,
        notes="Delivery follow-up required",
        structured_data_json=json.dumps({
            "materialsDeliveries": "Electrical conduits pending",
            "followUpActions": "Confirm delivery date",
        }),
        review_status=review_status,
        photos=[],
        db=db,
        current_user=world["manager"],
    ))


def response_bytes(response) -> bytes:
    async def consume() -> bytes:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        return b"".join(chunks)

    return asyncio.run(consume())


def test_active_default_template_resolves_without_a_company(db, independent_world):
    result = get_active_site_report_template(
        project_id=independent_world["project"].id,
        db=db,
        current_user=independent_world["manager"],
    )

    assert result.company_id is None
    assert result.project_id == independent_world["project"].id
    assert result.name == "Constrix Site Report"
    assert any(field.key == "summaryText" for field in result.fields)
    db.refresh(independent_world["project"])
    assert independent_world["project"].company_id is None


def test_administrator_can_version_an_arabic_template_for_an_independent_project(db, independent_world):
    data = SiteReportTemplateUpdate.model_validate({
        "projectId": str(independent_world["project"].id),
        "name": "تقرير الموقع اليومي",
        "language": "ar",
        "fields": [
            {
                "key": "reportDate", "labelEn": "Report date", "labelAr": "تاريخ التقرير",
                "fieldType": "date", "required": True, "order": 0, "options": [],
            },
            {
                "key": "summaryText", "labelEn": "Summary", "labelAr": "الملخص",
                "fieldType": "multiline", "required": True, "order": 1, "options": [],
            },
        ],
    })
    with patch("app.api.site_reports.require"), patch(
        "app.api.site_reports.user_has_project_access", return_value=True,
    ):
        saved = replace_active_site_report_template(
            data=data, db=db, current_user=independent_world["manager"],
        )

    assert saved.company_id is None
    assert saved.project_id == independent_world["project"].id
    assert saved.language == "ar"
    resolved = get_active_site_report_template(
        project_id=independent_world["project"].id,
        db=db,
        current_user=independent_world["manager"],
    )
    assert resolved.id == saved.id
    assert resolved.language == "ar"


def test_manual_draft_edit_submit_and_word_download_without_company(db, independent_world):
    draft = create_report(db, independent_world, review_status="draft")
    assert draft.template_id is None
    assert draft.template_snapshot["companyId"] is None
    assert draft.template_snapshot["projectId"] == str(independent_world["project"].id)
    assert draft.structured_data["workersCount"] == 8
    assert draft.structured_data["materialsDeliveries"] == "Electrical conduits pending"

    submitted = update_site_report_draft(
        draft.id,
        SiteReportUpdate(
            work_in_progress="Third-floor conduits",
            structured_data={"followUpActions": "Delivery confirmed for Sunday"},
            review_status="submitted",
        ),
        db=db,
        current_user=independent_world["manager"],
    )
    assert submitted.review_status == "submitted"
    assert submitted.acknowledged_by_id == independent_world["manager"].id
    assert submitted.reviewed_by_id is None
    assert submitted.structured_data["workInProgress"] == "Third-floor conduits"
    assert submitted.structured_data["followUpActions"] == "Delivery confirmed for Sunday"

    response = download_site_report_word(
        report_id=submitted.id,
        db=db,
        current_user=independent_world["manager"],
    )
    output = response_bytes(response)
    reopened = Document(BytesIO(output))
    cells = [
        cell.text
        for table in reopened.tables
        for row in table.rows
        for cell in row.cells
    ]
    assert independent_world["project"].name in cells
    assert "Independent PM" in cells
    assert "First-floor electrical installation" in cells
    assert "Delivery confirmed for Sunday" in cells
    assert all("{{" not in paragraph.text for paragraph in reopened.paragraphs)


def test_voice_report_draft_is_independent_and_idempotent(db, independent_world):
    command = VoiceAnalysis(
        project_id=independent_world["project"].id,
        user_id=independent_world["manager"].id,
        raw_transcript="We completed the first-floor electrical installation.",
        normalized_transcript="We completed the first-floor electrical installation.",
        structured_result={
            "summary": "First-floor electrical installation completed",
            "workCompleted": ["First-floor electrical installation"],
        },
        is_saved_update=True,
    )
    db.add(command)
    db.commit()
    db.refresh(command)
    request = VoiceReportDraftRequest(idempotency_key="independent-voice-report-001")

    first = create_site_report_draft_from_voice(
        command.id, request, db=db, current_user=independent_world["manager"],
    )
    second = create_site_report_draft_from_voice(
        command.id, request, db=db, current_user=independent_world["manager"],
    )

    assert second.id == first.id
    assert first.template_id is None
    assert first.template_snapshot["companyId"] is None
    assert db.query(SiteReport).filter(
        SiteReport.voice_analysis_id == command.id,
    ).count() == 1


def test_adaptive_voice_draft_can_be_edited_submitted_and_downloaded_without_company(db, independent_world):
    transcript = "Electrical installation on the first floor is complete; second floor work continues."
    command = VoiceAnalysis(
        project_id=independent_world["project"].id,
        user_id=independent_world["manager"].id,
        raw_transcript=transcript, normalized_transcript=transcript,
        structured_result={"summary": transcript}, is_saved_update=True,
    )
    db.add(command); db.commit(); db.refresh(command)
    plan = ReportDocument(language="ar", direction="rtl", title="تقرير تقدم الأعمال", sections=[
        ReportSection(heading="التقدم", blocks=[ReportBlock(type="paragraph", text="اكتملت كهرباء الطابق الأول، والعمل مستمر في الثاني.", source_references=["Electrical installation on the first floor is complete", "second floor work continues"])]),
    ])
    with patch("app.api.voice.plan_report", return_value=plan) as planner:
        draft = create_site_report_draft_from_voice(
            command.id,
            VoiceReportDraftRequest(idempotency_key="independent-adaptive-report-001", output_language="ar"),
            db=db, current_user=independent_world["manager"],
        )
    planner.assert_called_once_with(transcript, "ar")
    assert draft.template_snapshot["language"] == "ar"
    assert draft.structured_data["reportDocument"]["title"] == "تقرير تقدم الأعمال"
    plan.title = "تقرير تقدم الكهرباء"
    submitted = update_site_report_draft(
        draft.id, SiteReportUpdate(report_document=plan, review_status="submitted"),
        db=db, current_user=independent_world["manager"],
    )
    assert submitted.review_status == "submitted"
    output = response_bytes(download_site_report_word(
        report_id=submitted.id, db=db, current_user=independent_world["manager"],
    ))
    reopened = Document(BytesIO(output))
    assert "تقرير تقدم الكهرباء" in [paragraph.text for paragraph in reopened.paragraphs]
    assert "اكتملت كهرباء الطابق الأول، والعمل مستمر في الثاني." in [paragraph.text for paragraph in reopened.paragraphs]


def test_unauthorized_user_cannot_open_or_file_independent_reports(db, independent_world):
    with pytest.raises(HTTPException) as template_error:
        get_active_site_report_template(
            project_id=independent_world["project"].id,
            db=db,
            current_user=independent_world["outsider"],
        )
    assert template_error.value.status_code == 403

    with pytest.raises(HTTPException) as submit_error:
        create_report(
            db,
            {**independent_world, "manager": independent_world["outsider"]},
            review_status="submitted",
        )
    assert submit_error.value.status_code == 403


def test_submitted_report_cannot_be_submitted_again(db, independent_world):
    report = create_report(db, independent_world, review_status="submitted")
    with pytest.raises(HTTPException) as raised:
        update_site_report_draft(
            report.id,
            SiteReportUpdate(review_status="submitted"),
            db=db,
            current_user=independent_world["manager"],
        )
    assert raised.value.status_code == 409
