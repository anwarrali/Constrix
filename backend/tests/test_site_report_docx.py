from contextlib import contextmanager
import asyncio
from datetime import date, datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from zipfile import ZipFile

import pytest
from docx import Document
from docx.enum.table import WD_TABLE_DIRECTION
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from app.api.site_reports import (
    download_site_report_word,
    upload_active_site_report_word_template,
)
from app.models.company import Company
from app.models.project import Project
from app.models.site_report import SiteReport, SiteReportTemplate
from app.models.user import User
from app.services.site_report_docx import (
    DOCX_MEDIA_TYPE,
    UnsafeDocxTemplate,
    render_report_docx,
    report_context,
    validate_docx_template,
)


def template_bytes() -> bytes:
    document = Document()
    document.sections[0].header.paragraphs[0].text = "{{company_name}}"
    document.add_paragraph("Project: {{project_name}}")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Completed"
    table.cell(0, 1).text = "{{completed_work}}"
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def test_docx_template_validation_and_render_preserve_header_and_table():
    source = template_bytes()
    assert validate_docx_template(source) == ["company_name", "completed_work", "project_name"]
    result = render_report_docx(source, {
        "company_name": "Constrix Office", "project_name": "Al Noor",
        "completed_work": "First floor electrical\nTesting complete",
    })
    reopened = Document(BytesIO(result))
    assert reopened.sections[0].header.paragraphs[0].text == "Constrix Office"
    assert reopened.paragraphs[0].text == "Project: Al Noor"
    assert reopened.tables[0].cell(0, 1).text == "First floor electrical\nTesting complete"


def test_docx_rejects_unknown_variables_and_embedded_objects():
    document = Document()
    document.add_paragraph("{{run_program}}")
    output = BytesIO(); document.save(output)
    with pytest.raises(UnsafeDocxTemplate, match="Unsupported template variables"):
        validate_docx_template(output.getvalue())

    for unsafe_part in (
        "word/embeddings/object.bin",
        "word/activeX/activeX1.bin",
    ):
        malicious = BytesIO()
        with ZipFile(malicious, "w") as archive:
            archive.writestr("[Content_Types].xml", "x")
            archive.writestr("word/document.xml", "{{project_name}}")
            archive.writestr(unsafe_part, b"x")
        with pytest.raises(UnsafeDocxTemplate, match="embedded executable"):
            validate_docx_template(malicious.getvalue())


def test_report_context_uses_confirmed_structured_values_without_invention():
    report = SimpleNamespace(
        structured_data={"workCompleted": "Third floor", "workersCount": 8},
        issues_summary=None, delays="Conduits missing", summary_text="Daily visit",
        report_date=SimpleNamespace(isoformat=lambda: "2026-11-12"), id="12345678-abcd",
        report_version=2, template_snapshot={"name": "Daily Site Report"},
        weather_conditions=None, workers_count=None, equipment=None,
        work_completed=None, work_in_progress=None, notes=None,
        acknowledged_by_id="user", acknowledged_at=SimpleNamespace(isoformat=lambda: "2026-11-12T10:00:00+00:00"),
    )
    values = report_context(
        report, SimpleNamespace(name="Al Noor", location="Nablus"),
        SimpleNamespace(full_name="Rana Engineer"), SimpleNamespace(name="Constrix"),
    )
    assert values["completed_work"] == "Third floor"
    assert values["workers_count"] == "8"
    assert values["weather"] == ""
    assert values["issues_and_delays"] == "Conduits missing"


def test_report_context_has_no_fictional_company_for_an_independent_project():
    report = SimpleNamespace(
        structured_data={}, issues_summary=None, delays=None,
        summary_text="Independent project report",
        report_date=date(2026, 11, 13), id="12345678-abcd",
        report_version=1, template_snapshot={"name": "Constrix Site Report"},
        weather_conditions=None, workers_count=None, equipment=None,
        work_completed=None, work_in_progress=None, notes=None,
        acknowledged_by_id="user",
        acknowledged_at=datetime(2026, 11, 13, 9, 30, tzinfo=timezone.utc),
    )
    values = report_context(
        report, SimpleNamespace(name="Independent Tower", location="Nablus"),
        SimpleNamespace(full_name="Rana Engineer"), None,
    )

    assert values["company_name"] == ""
    assert values["project_name"] == "Independent Tower"


def test_default_arabic_docx_uses_arabic_labels_and_acknowledgement():
    report = SimpleNamespace(
        structured_data={"workCompleted": "تم صب السقف"},
        issues_summary=None, delays=None, summary_text="زيارة يومية",
        report_date=date(2026, 11, 13), id="12345678-abcd",
        report_version=1,
        template_snapshot={"name": "التقرير اليومي", "language": "ar"},
        weather_conditions=None, workers_count=None, equipment=None,
        work_completed=None, work_in_progress=None, notes=None,
        acknowledged_by_id="user",
        acknowledged_at=datetime(2026, 11, 13, 9, 30, tzinfo=timezone.utc),
    )
    values = report_context(
        report, SimpleNamespace(name="مشروع النور", location="نابلس"),
        SimpleNamespace(full_name="رنا المهندسة"), None,
    )
    result = render_report_docx(None, values, language="ar")
    reopened = Document(BytesIO(result))
    cells = [cell.text for table in reopened.tables for row in table.rows for cell in row.cells]

    assert "رقم التقرير" in cells
    assert "الأعمال المنجزة" in cells
    assert "أقرّه رنا المهندسة" in cells
    assert reopened.tables[0].table_direction == WD_TABLE_DIRECTION.RTL


def test_default_docx_rows_follow_the_saved_template_fields_and_order():
    result = render_report_docx(
        None,
        {
            "report_number": "SR-1",
            "project_name": "Al Noor",
            "engineer_name": "Rana",
            "field:summaryText": "Daily summary",
            "field:workersCount": "12",
        },
        language="en",
        fields=[
            {"key": "workersCount", "labelEn": "Crew size", "labelAr": "عدد الطاقم", "order": 1},
            {"key": "summaryText", "labelEn": "Administrator summary", "labelAr": "ملخص الإدارة", "order": 0},
        ],
    )
    reopened = Document(BytesIO(result))
    rows = [(row.cells[0].text, row.cells[1].text) for row in reopened.tables[0].rows]

    assert rows[-2:] == [
        ("Administrator summary", "Daily summary"),
        ("Crew size", "12"),
    ]
    assert all(label != "Weather" for label, _ in rows)


def word_upload(data: bytes) -> UploadFile:
    return UploadFile(
        filename="company-site-report.docx",
        file=BytesIO(data),
        headers=Headers({"content-type": DOCX_MEDIA_TYPE}),
    )


def test_docx_upload_rejects_cross_company_access_before_storage():
    project_id, company_id = uuid4(), uuid4()
    db = MagicMock()
    db.get.return_value = SimpleNamespace(id=project_id, company_id=company_id)
    user = SimpleNamespace(id=uuid4(), company_id=uuid4())

    with patch("app.api.site_reports.require"), patch(
        "app.api.site_reports.user_has_project_access", return_value=True,
    ), patch(
        "app.api.site_reports.private_storage.save", new_callable=AsyncMock,
    ) as save:
        with pytest.raises(HTTPException) as raised:
            asyncio.run(upload_active_site_report_word_template(
                project_id=project_id,
                file=word_upload(template_bytes()),
                db=db,
                current_user=user,
            ))

    assert raised.value.status_code == 403
    save.assert_not_awaited()


def test_docx_upload_creates_an_immutable_template_version():
    project_id, company_id = uuid4(), uuid4()
    project = SimpleNamespace(id=project_id, company_id=company_id)
    previous = SimpleNamespace(is_active=True)
    user = SimpleNamespace(id=uuid4(), company_id=company_id)
    db = MagicMock()
    db.get.return_value = project
    query = db.query.return_value.filter.return_value
    query.all.return_value = [previous]
    query.scalar.return_value = 4
    snapshot = {"name": "Daily Site Report", "language": "ar", "fields": [{"key": "summaryText"}]}

    with patch("app.api.site_reports.require"), patch(
        "app.api.site_reports.user_has_project_access", return_value=True,
    ), patch(
        "app.api.site_reports.active_template", return_value=(previous, snapshot),
    ), patch(
        "app.api.site_reports.private_storage.save",
        new_callable=AsyncMock,
        return_value=("site-report-templates/company-v5.docx", None),
    ), patch("app.api.site_reports.record_audit"):
        created = asyncio.run(upload_active_site_report_word_template(
            project_id=project_id,
            file=word_upload(template_bytes()),
            db=db,
            current_user=user,
        ))

    assert previous.is_active is False
    assert created.version == 5
    assert created.language == "ar"
    assert created.company_id == company_id
    assert created.docx_storage_key == "site-report-templates/company-v5.docx"
    assert created.docx_filename == "company-site-report.docx"
    assert created.docx_placeholders == [
        "company_name", "completed_work", "project_name",
    ]
    db.commit.assert_called_once()


@contextmanager
def _export_access(*, client=False):
    with patch("app.api.site_reports.require"), patch(
        "app.api.site_reports.user_has_project_access", return_value=True,
    ), patch(
        "app.api.site_reports.rbac.is_client_participant", return_value=client,
    ):
        yield


def _draft_report(author_id):
    return SimpleNamespace(
        id=uuid4(), project_id=uuid4(), submitted_by_id=author_id,
        review_status="draft", acknowledged_by_id=None, acknowledged_at=None,
        template_id=None, task_id=None,
        structured_data={"workCompleted": "Slab B2 poured"},
        issues_summary=None, delays=None, summary_text="AI draft",
        report_date=date(2026, 12, 16), report_version=1,
        template_snapshot={"name": "Daily Site Report"},
        weather_conditions=None, workers_count=None, equipment=None,
        work_completed=None, work_in_progress=None, notes=None,
    )


def _db_for(report):
    project = SimpleNamespace(id=report.project_id, company_id=None, name="P", location="L")
    engineer = SimpleNamespace(id=report.submitted_by_id, full_name="Site Engineer")
    db = MagicMock()
    db.get.side_effect = lambda model, identity: {
        SiteReport: report, Project: project, User: engineer,
    }.get(model)
    return db


def test_the_author_can_take_their_own_draft_into_word():
    author = uuid4()
    report = _draft_report(author)
    with _export_access():
        response = download_site_report_word(
            report_id=report.id, db=_db_for(report), current_user=SimpleNamespace(id=author),
        )
    assert response.media_type == DOCX_MEDIA_TYPE
    assert "-draft.docx" in response.headers["content-disposition"]


def test_someone_elses_draft_cannot_be_exported():
    report = _draft_report(uuid4())
    with _export_access(), pytest.raises(HTTPException) as raised:
        download_site_report_word(
            report_id=report.id, db=_db_for(report), current_user=SimpleNamespace(id=uuid4()),
        )
    assert raised.value.status_code == 403


def test_download_endpoint_generates_a_reopenable_confirmed_docx():
    report_id, project_id, company_id, engineer_id = (
        uuid4(), uuid4(), uuid4(), uuid4(),
    )
    acknowledged_at = datetime(2026, 11, 13, 9, 30, tzinfo=timezone.utc)
    report = SimpleNamespace(
        id=report_id, project_id=project_id, submitted_by_id=engineer_id,
        review_status="submitted", acknowledged_by_id=engineer_id,
        acknowledged_at=acknowledged_at, template_id=None, task_id=None,
        structured_data={"workCompleted": "First-floor electrical installation"},
        issues_summary=None, delays=None, summary_text="Site visit complete",
        report_date=date(2026, 11, 13), report_version=1,
        template_snapshot={"name": "Daily Site Report"},
        weather_conditions=None, workers_count=None, equipment=None,
        work_completed=None, work_in_progress=None, notes=None,
    )
    project = SimpleNamespace(
        id=project_id, company_id=company_id, name="Al Noor", location="Nablus",
    )
    company = SimpleNamespace(id=company_id, name="Constrix Office")
    engineer = SimpleNamespace(id=engineer_id, full_name="Rana Engineer")
    db = MagicMock()

    def get(model, identity):
        return {
            SiteReport: report,
            Project: project,
            Company: company,
            User: engineer,
        }.get(model)

    db.get.side_effect = get
    with _export_access():
        response = download_site_report_word(
            report_id=report_id, db=db, current_user=SimpleNamespace(id=uuid4()),
        )

    async def body() -> bytes:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        return b"".join(chunks)

    output = asyncio.run(body())
    reopened = Document(BytesIO(output))
    cells = [cell.text for table in reopened.tables for row in table.rows for cell in row.cells]
    assert "First-floor electrical installation" in cells
    assert "Acknowledged by Rana Engineer" in cells
    assert response.media_type == DOCX_MEDIA_TYPE
    assert "site-report-2026-11-13-v1.docx" in response.headers["content-disposition"]


def test_download_rejects_a_template_owned_by_another_company():
    report_id, project_id, company_id, engineer_id = (
        uuid4(), uuid4(), uuid4(), uuid4(),
    )
    template_id = uuid4()
    report = SimpleNamespace(
        id=report_id, project_id=project_id, submitted_by_id=engineer_id,
        review_status="submitted", acknowledged_by_id=engineer_id,
        template_id=template_id, task_id=None,
    )
    project = SimpleNamespace(id=project_id, company_id=company_id)
    company = SimpleNamespace(id=company_id)
    engineer = SimpleNamespace(id=engineer_id)
    template = SimpleNamespace(id=template_id, company_id=uuid4())
    report.template_snapshot = {"companyId": str(template.company_id)}
    db = MagicMock()

    def get(model, identity):
        return {
            SiteReport: report,
            Project: project,
            Company: company,
            User: engineer,
            SiteReportTemplate: template,
        }.get(model)

    db.get.side_effect = get
    with _export_access(), pytest.raises(HTTPException) as raised:
        download_site_report_word(
            report_id=report_id, db=db, current_user=SimpleNamespace(id=uuid4()),
        )

    assert raised.value.status_code == 403
