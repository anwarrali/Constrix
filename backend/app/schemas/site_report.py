from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Any, Literal, Optional, List
from uuid import UUID
from datetime import date, datetime
from app.models.enums import VoiceProcessingStatus
from app.schemas.user import CamelModel, UserOut
from app.schemas.report_document import ReportDocument

class VoiceRecordingBase(CamelModel):
    audio_file_url: str
    duration_seconds: Optional[int] = None
    transcript_text: Optional[str] = None
    transcript_language: Optional[str] = None
    confidence_score: Optional[float] = None
    status: VoiceProcessingStatus = VoiceProcessingStatus.UPLOADED
    processing_error: Optional[str] = None

class VoiceRecordingCreate(CamelModel):
    project_id: UUID
    linked_task_id: Optional[UUID] = None
    audio_file_url: str
    duration_seconds: Optional[int] = None

class VoiceRecordingOut(VoiceRecordingBase):
    id: UUID
    project_id: UUID
    recorded_by_id: UUID
    created_at: datetime
    updated_at: datetime

class SiteReportBase(CamelModel):
    site_visit_id: Optional[UUID] = None
    report_date: date
    summary_text: Optional[str] = None
    progress_percentage_reported: Optional[float] = None
    weather_conditions: Optional[str] = None
    workers_count: Optional[int] = None
    equipment: Optional[str] = None
    work_completed: Optional[str] = None
    work_in_progress: Optional[str] = None
    delays: Optional[str] = None
    issues_summary: Optional[str] = None
    notes: Optional[str] = None
    review_status: str = "submitted"
    reviewed_by_id: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    voice_recording_id: Optional[UUID] = None
    #: The discipline this visit covered, when one could be determined. A
    #: project with several site engineers needs it to tell their reports
    #: apart; a general walk of the whole site legitimately has none.
    discipline_id: Optional[UUID] = None
    voice_analysis_id: Optional[UUID] = None
    template_id: Optional[UUID] = None
    template_version: int = 1
    template_snapshot: Optional[dict[str, Any]] = None
    structured_data: Optional[dict[str, Any]] = None
    source_trace: Optional[dict[str, Any]] = None
    missing_required_fields: List[str] = Field(default_factory=list)
    report_version: int = 1
    acknowledged_by_id: Optional[UUID] = None
    acknowledged_at: Optional[datetime] = None

    @field_validator("missing_required_fields", mode="before")
    @classmethod
    def default_missing_fields(cls, value):
        return value or []

class SiteReportCreate(CamelModel):
    project_id: UUID
    task_id: Optional[UUID] = None
    site_visit_id: Optional[UUID] = None
    report_date: date
    summary_text: Optional[str] = None
    progress_percentage_reported: Optional[float] = None
    weather_conditions: Optional[str] = None
    voice_recording_id: Optional[UUID] = None


class SiteReportUpdate(CamelModel):
    task_id: Optional[UUID] = None
    report_date: Optional[date] = None
    summary_text: Optional[str] = None
    progress_percentage_reported: Optional[float] = None
    weather_conditions: Optional[str] = None
    workers_count: Optional[int] = None
    equipment: Optional[str] = None
    work_completed: Optional[str] = None
    work_in_progress: Optional[str] = None
    delays: Optional[str] = None
    issues_summary: Optional[str] = None
    notes: Optional[str] = None
    review_status: Optional[str] = None
    structured_data: Optional[dict[str, Any]] = None
    report_document: Optional[ReportDocument] = None

class SiteReportOut(SiteReportBase):
    id: UUID
    project_id: UUID
    task_id: Optional[UUID] = None
    submitted_by_id: UUID
    submitted_by: Optional[UserOut] = None
    voice_recording: Optional[VoiceRecordingOut] = None
    created_at: datetime
    updated_at: datetime
    attachment_count: int = 0
    rejection_reason: Optional[str] = None
    reviewed_by: Optional[UserOut] = None
    acknowledged_by: Optional[UserOut] = None


class SiteReportReviewRequest(CamelModel):
    approved: bool
    rejection_reason: Optional[str] = None


TEMPLATE_FIELD_KEYS = {
    "reportDate", "location", "summaryText", "workCompleted", "workInProgress",
    "delays", "materialsDeliveries", "workersCount", "equipment",
    "safetyObservations", "qualityObservations", "issuesSummary",
    "followUpActions", "notes",
}


class SiteReportTemplateField(CamelModel):
    key: str = Field(min_length=2, max_length=60)
    label_en: str = Field(min_length=1, max_length=120)
    label_ar: str = Field(min_length=1, max_length=120)
    field_type: Literal["text", "multiline", "date", "number", "select"]
    required: bool = False
    order: int = Field(ge=0, le=100)
    options: List[str] = Field(default_factory=list, max_length=30)

    @field_validator("key")
    @classmethod
    def supported_key(cls, value: str) -> str:
        if value not in TEMPLATE_FIELD_KEYS:
            raise ValueError("Unsupported site report field")
        return value

    @model_validator(mode="after")
    def select_has_options(self):
        if self.field_type == "select" and not self.options:
            raise ValueError("Select fields require options")
        if self.field_type != "select" and self.options:
            raise ValueError("Only select fields may define options")
        return self


class SiteReportTemplateUpdate(CamelModel):
    project_id: UUID
    name: str = Field(default="Site report", min_length=2, max_length=120)
    language: Literal["ar", "en"] = "en"
    fields: List[SiteReportTemplateField] = Field(min_length=1, max_length=30)

    @field_validator("fields")
    @classmethod
    def unique_fields(cls, value: List[SiteReportTemplateField]):
        keys = [field.key for field in value]
        if len(keys) != len(set(keys)):
            raise ValueError("Template field keys must be unique")
        orders = [field.order for field in value]
        if len(orders) != len(set(orders)):
            raise ValueError("Template field order values must be unique")
        return sorted(value, key=lambda field: field.order)


class SiteReportTemplateOut(CamelModel):
    id: Optional[UUID] = None
    # Null identifies the built-in Constrix template used by independent
    # projects or a project-scoped independent template.
    company_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    name: str
    language: Literal["ar", "en"] = "en"
    version: int
    is_active: bool = True
    fields: List[SiteReportTemplateField]
    docx_filename: Optional[str] = None
    docx_placeholders: List[str] = Field(default_factory=list)
    created_by_id: Optional[UUID] = None
    created_at: Optional[datetime] = None


class VoiceReportDraftRequest(CamelModel):
    idempotency_key: str = Field(min_length=8, max_length=100)
    output_language: Optional[Literal["ar", "en"]] = None
    report_document: Optional[ReportDocument] = None
