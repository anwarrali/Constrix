from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.site_report import SiteReport
from app.models.voice_analysis import VoiceAnalysis
from app.schemas.site_report import SiteReportTemplateOut, SiteReportTemplateUpdate
from app.services.site_report_generation import (
    DEFAULT_TEMPLATE_FIELDS,
    active_template,
    missing_required_fields,
    voice_report_values,
)
from app.api.voice import router as voice_router
from app.api.site_reports import router as site_report_router


def command(structured_result: dict, transcript: str) -> VoiceAnalysis:
    item = VoiceAnalysis(
        id=uuid4(), project_id=uuid4(), user_id=uuid4(),
        raw_transcript=transcript, normalized_transcript=transcript,
        structured_result=structured_result,
    )
    item.action_drafts = []
    return item


def test_mixed_language_construction_update_maps_only_reported_facts():
    item = command(
        {
            "summary": "تم إنهاء slab reinforcement للطابق الأول",
            "workCompleted": ["slab reinforcement — first floor"],
            "materials": [{"name": "electrical conduits", "status": "incomplete"}],
            "location": {"text": "الطابق الأول"},
            "problems": [],
        },
        "خلصنا slab reinforcement للطابق الأول والـ electrical conduits لسه ناقصة",
    )

    values, trace = voice_report_values(item, date(2026, 11, 11))

    assert values["location"] == "الطابق الأول"
    assert "slab reinforcement" in values["workCompleted"]
    assert "electrical conduits" in values["materialsDeliveries"]
    assert "workersCount" not in values  # never invent an unreported quantity
    assert trace["workCompleted"]["source"] == "voice_transcript"
    assert trace["workCompleted"]["confidence"] == "ai_extracted_unconfirmed"


def test_original_meaning_is_preserved_when_extraction_is_partial():
    spoken = "The contractor has not delivered the required waterproofing materials."
    values, _ = voice_report_values(command({"summary": spoken}, spoken), date(2026, 11, 11))
    assert values["summaryText"] == spoken
    assert "workersCount" not in values
    assert "equipment" not in values


def test_required_fields_are_validated_against_the_saved_template_snapshot():
    snapshot = {"fields": [
        {**DEFAULT_TEMPLATE_FIELDS[0]},
        {**DEFAULT_TEMPLATE_FIELDS[2]},
        {"key": "safetyObservations", "required": True},
    ]}
    values = {"reportDate": "2026-11-11", "summaryText": "Concrete pour observed"}
    assert missing_required_fields(snapshot, values) == ["safetyObservations"]

    # A later template change does not reinterpret the historical snapshot.
    later = {"fields": [{"key": "qualityObservations", "required": True}]}
    assert missing_required_fields(snapshot, values) == ["safetyObservations"]
    assert missing_required_fields(later, values) == ["qualityObservations"]


def test_template_contract_rejects_duplicate_or_unsafe_fields():
    base = {
        "projectId": str(uuid4()), "name": "Daily site report",
        "language": "ar",
        "fields": [{
            "key": "summaryText", "labelEn": "Summary", "labelAr": "الملخص",
            "fieldType": "multiline", "required": True, "order": 0, "options": [],
        }],
    }
    validated = SiteReportTemplateUpdate.model_validate(base)
    assert validated.fields[0].key == "summaryText"
    assert validated.language == "ar"

    with pytest.raises(ValidationError):
        SiteReportTemplateUpdate.model_validate({**base, "language": "fr"})

    duplicate = {**base, "fields": [base["fields"][0], {**base["fields"][0]}]}
    with pytest.raises(ValidationError):
        SiteReportTemplateUpdate.model_validate(duplicate)

    unsafe = {**base, "fields": [{**base["fields"][0], "key": "javascript"}]}
    with pytest.raises(ValidationError):
        SiteReportTemplateUpdate.model_validate(unsafe)


def test_one_report_per_voice_update_is_a_database_constraint():
    constraints = {constraint.name for constraint in SiteReport.__table__.constraints}
    assert "uq_site_report_voice_analysis" in constraints


def test_phase02_mutations_are_explicit_api_actions():
    voice_paths = {route.path for route in voice_router.routes}
    report_paths = {route.path for route in site_report_router.routes}
    assert "/voice/commands/{command_id}/save-update" in voice_paths
    assert "/voice/commands/{command_id}/site-report-draft" in voice_paths
    assert "/site-report-templates/active" in report_paths


def test_independent_project_resolves_the_default_template_when_no_project_template_exists():
    project_id = uuid4()
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
    template, snapshot = active_template(db, None, project_id)

    assert template is None
    assert snapshot["companyId"] is None
    assert snapshot["projectId"] == str(project_id)
    assert snapshot["name"] == "Constrix Site Report"
    assert snapshot["language"] == "en"
    assert snapshot["fields"] == DEFAULT_TEMPLATE_FIELDS
    assert SiteReportTemplateOut.model_validate(snapshot).company_id is None


def test_independent_project_resolves_its_administrator_template():
    project_id = uuid4()
    stored = SimpleNamespace(
        id=uuid4(), company_id=None, project_id=project_id,
        name="تقرير المشروع", language="ar", version=3,
        fields=[{**DEFAULT_TEMPLATE_FIELDS[0]}],
        docx_filename=None, docx_placeholders=[],
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = stored

    template, snapshot = active_template(db, None, project_id)

    assert template is stored
    assert snapshot["companyId"] is None
    assert snapshot["projectId"] == str(project_id)
    assert snapshot["language"] == "ar"


def test_company_project_still_resolves_its_active_template():
    company_id = uuid4()
    stored = SimpleNamespace(
        id=uuid4(), company_id=company_id, name="Company Daily Report",
        language="ar", version=7, fields=[{**DEFAULT_TEMPLATE_FIELDS[0]}],
        docx_filename="company.docx", docx_placeholders=["project_name"],
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = stored

    template, snapshot = active_template(db, company_id)

    assert template is stored
    assert snapshot["companyId"] == str(company_id)
    assert snapshot["version"] == 7
    assert snapshot["language"] == "ar"
    assert snapshot["docxFilename"] == "company.docx"

