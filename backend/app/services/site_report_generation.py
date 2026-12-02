"""Safe mapping between saved voice updates and the existing SiteReport model.

No model call happens here. Voice extraction already produced a validated
ConstructionVoiceResult; this module only maps that closed schema into a
versioned report template and records where each value came from.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.site_report import SiteReport, SiteReportTemplate
from app.models.voice_analysis import VoiceAnalysis


DEFAULT_TEMPLATE_FIELDS = [
    {"key": "reportDate", "labelEn": "Visit date", "labelAr": "تاريخ الزيارة", "fieldType": "date", "required": True, "order": 0, "options": []},
    {"key": "location", "labelEn": "Location / building area", "labelAr": "الموقع / منطقة المبنى", "fieldType": "text", "required": False, "order": 1, "options": []},
    {"key": "summaryText", "labelEn": "General summary", "labelAr": "الملخص العام", "fieldType": "multiline", "required": True, "order": 2, "options": []},
    {"key": "workCompleted", "labelEn": "Work completed", "labelAr": "الأعمال المنجزة", "fieldType": "multiline", "required": False, "order": 3, "options": []},
    {"key": "workInProgress", "labelEn": "Work in progress", "labelAr": "الأعمال قيد التنفيذ", "fieldType": "multiline", "required": False, "order": 4, "options": []},
    {"key": "delays", "labelEn": "Delays / obstacles", "labelAr": "التأخيرات / العوائق", "fieldType": "multiline", "required": False, "order": 5, "options": []},
    {"key": "materialsDeliveries", "labelEn": "Materials and deliveries", "labelAr": "المواد والتوريدات", "fieldType": "multiline", "required": False, "order": 6, "options": []},
    {"key": "workersCount", "labelEn": "Workforce count", "labelAr": "عدد العمال", "fieldType": "number", "required": False, "order": 7, "options": []},
    {"key": "equipment", "labelEn": "Equipment observations", "labelAr": "ملاحظات المعدات", "fieldType": "multiline", "required": False, "order": 8, "options": []},
    {"key": "safetyObservations", "labelEn": "Safety observations", "labelAr": "ملاحظات السلامة", "fieldType": "multiline", "required": False, "order": 9, "options": []},
    {"key": "qualityObservations", "labelEn": "Quality observations", "labelAr": "ملاحظات الجودة", "fieldType": "multiline", "required": False, "order": 10, "options": []},
    {"key": "followUpActions", "labelEn": "Recommended follow-up", "labelAr": "إجراءات المتابعة المقترحة", "fieldType": "multiline", "required": False, "order": 11, "options": []},
    {"key": "notes", "labelEn": "General remarks", "labelAr": "ملاحظات عامة", "fieldType": "multiline", "required": False, "order": 12, "options": []},
]


def active_template(
    db: Session,
    company_id: UUID | None,
    project_id: UUID | None = None,
) -> tuple[SiteReportTemplate | None, dict[str, Any]]:
    """Resolve the immutable report schema for either project ownership model.

    Company templates stay company-scoped database rows. Independent projects
    first resolve an administrator-managed project template and otherwise use
    the built-in Constrix snapshot. No synthetic company or globally shared
    template row is created.
    """
    template = None
    if company_id is not None:
        template = db.query(SiteReportTemplate).filter(
            SiteReportTemplate.company_id == company_id,
            SiteReportTemplate.is_active.is_(True),
        ).order_by(SiteReportTemplate.version.desc()).first()
    elif project_id is not None:
        template = db.query(SiteReportTemplate).filter(
            SiteReportTemplate.project_id == project_id,
            SiteReportTemplate.is_active.is_(True),
        ).order_by(SiteReportTemplate.version.desc()).first()
    if template:
        return template, {
            "id": str(template.id),
            "companyId": str(company_id) if company_id is not None else None,
            "name": template.name,
            "projectId": str(getattr(template, "project_id", None)) if getattr(template, "project_id", None) else None,
            "language": getattr(template, "language", "en"),
            "version": template.version, "isActive": True, "fields": deepcopy(template.fields),
            "docxFilename": template.docx_filename,
            "docxPlaceholders": list(template.docx_placeholders or []),
        }
    return None, {
        "id": None,
        "companyId": str(company_id) if company_id is not None else None,
        "projectId": str(project_id) if company_id is None and project_id is not None else None,
        "name": "Constrix Site Report",
        "language": "en",
        "version": 1, "isActive": True, "fields": deepcopy(DEFAULT_TEMPLATE_FIELDS),
        "docxFilename": None, "docxPlaceholders": [],
    }


def _join(value: Any) -> str | None:
    if isinstance(value, list):
        parts = [str(item).strip() for item in value if str(item).strip()]
        return "\n".join(parts) or None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _action_payload(command: VoiceAnalysis) -> dict[str, Any]:
    for draft in command.action_drafts:
        if str(getattr(draft.action_type, "value", draft.action_type)) == "CREATE_SITE_REPORT_DRAFT":
            return dict(draft.user_edited_payload or draft.extracted_payload or {})
    return {}


def voice_report_values(command: VoiceAnalysis, report_date: date) -> tuple[dict[str, Any], dict[str, Any]]:
    result = dict(command.structured_result or {})
    payload = _action_payload(command)
    transcript = (command.normalized_transcript or command.raw_transcript or "").strip()

    location = result.get("location") or {}
    materials = result.get("materials") or []
    problems = result.get("problems") or []
    safety = [item.get("description") for item in problems if str(item.get("type", "")).lower() == "safety"]
    other_problems = [item.get("description") for item in problems if str(item.get("type", "")).lower() != "safety"]

    structured = {
        "reportDate": report_date.isoformat(),
        "location": _join(payload.get("location") or location.get("text")),
        "summaryText": _join(payload.get("summaryText") or result.get("summary") or transcript),
        "workCompleted": _join(payload.get("workCompleted") or result.get("workCompleted")),
        "weatherConditions": _join(payload.get("weatherConditions")),
        "workInProgress": _join(payload.get("workInProgress") or result.get("workInProgress")),
        "delays": _join(payload.get("delays")),
        "materialsDeliveries": _join(payload.get("materialsDeliveries") or [
            " — ".join(filter(None, [str(item.get("name", "")).strip(), str(item.get("status", "")).strip()]))
            for item in materials if item.get("name")
        ]),
        "workersCount": payload.get("workersCount"),
        "equipment": _join(payload.get("equipment")),
        "safetyObservations": _join(payload.get("safetyObservations") or safety),
        "qualityObservations": _join(payload.get("qualityObservations")),
        "issuesSummary": _join(payload.get("issues") or other_problems),
        "followUpActions": _join(payload.get("followUpActions")),
        "notes": _join(payload.get("notes")),
    }
    structured = {key: value for key, value in structured.items() if value not in (None, "", [])}
    trace: dict[str, Any] = {}
    for key in structured:
        trace[key] = {
            "source": "project_metadata" if key == "reportDate" else "voice_transcript",
            "voiceAnalysisId": str(command.id),
            "confidence": "metadata" if key == "reportDate" else "ai_extracted_unconfirmed",
        }
    return structured, trace


def missing_required_fields(snapshot: dict[str, Any], structured: dict[str, Any]) -> list[str]:
    return [
        str(field["key"])
        for field in snapshot.get("fields", [])
        if field.get("required") and structured.get(str(field.get("key"))) in (None, "", [])
    ]


MODEL_FIELD_BY_TEMPLATE_KEY = {
    "summaryText": "summary_text", "workCompleted": "work_completed",
    "workInProgress": "work_in_progress", "delays": "delays",
    "workersCount": "workers_count", "equipment": "equipment",
    "issuesSummary": "issues_summary", "notes": "notes",
}


def apply_structured_values(report: SiteReport, structured: dict[str, Any]) -> None:
    for key, attr in MODEL_FIELD_BY_TEMPLATE_KEY.items():
        if key in structured:
            setattr(report, attr, structured[key])


def mark_user_edits(report: SiteReport, changed: dict[str, Any], user_id: UUID) -> None:
    structured = dict(report.structured_data or {})
    trace = dict(report.source_trace or {})
    for key, value in changed.items():
        structured[key] = value
        trace[key] = {"source": "explicit_user_edit", "userId": str(user_id), "confidence": "confirmed"}
    report.structured_data = structured
    report.source_trace = trace
    report.missing_required_fields = missing_required_fields(report.template_snapshot or {}, structured)

