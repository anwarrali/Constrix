from __future__ import annotations

from dataclasses import dataclass, field

from app.core.permission_catalogue import BY_CODE

SCOPE_ORG = "ORG"
SCOPE_PROJECT = "PROJECT"
SCOPE_BOTH = "BOTH"

PARTY_CLIENT = "CLIENT"
PARTY_MAIN_CONTRACTOR = "MAIN_CONTRACTOR"
PARTY_SUBCONTRACTOR = "SUBCONTRACTOR"
PARTY_CONSULTANT = "CONSULTANT"
PARTY_SUPPLIER = "SUPPLIER"
PARTY_AUTHORITY = "AUTHORITY"
PARTY_OTHER = "OTHER"

PARTY_KINDS: tuple[str, ...] = (
    PARTY_CLIENT, PARTY_MAIN_CONTRACTOR, PARTY_SUBCONTRACTOR,
    PARTY_CONSULTANT, PARTY_SUPPLIER, PARTY_AUTHORITY, PARTY_OTHER,
)

ORG_CONSULTING_OFFICE = "CONSULTING_OFFICE"
ORG_CONTRACTOR = "CONTRACTOR"
ORG_CLIENT = "CLIENT"
ORG_OTHER = "OTHER"


OFFICE_ADMINISTRATION: frozenset[str] = frozenset({
    "platform.manage_users", "platform.manage_permissions",
    "platform.create_project", "platform.view_all_projects",
    "project.manage_members", "project.edit", "project.manage_reminders",
    "project.delete", "task.view", "task.create", "task.edit",
    "task.update_progress", "task.view_all", "task.review", "schedule.view",
    "schedule.edit", "site_visit.schedule", "issue.create", "issue.resolve",
    "owner_request.create", "owner_request.review", "design_change.propose",
    "cost_validation.review", "ifc.view", "ifc.upload", "ifc.manage_version",
    "document.upload", "ai.view_insights", "ai.review_insight",
    "ai.promote_insight", "org.manage_roles", "org.manage_disciplines",
    "org.manage_settings", "project.manage_parties", "project.invite_external",
    "document.share_external", "project.view_all_disciplines", "ifc.compare",
    "ifc.review_finding", "ifc.review_suggestion", "ifc.download",
    "ifc.manage_link", "document.view", "site_report.view", "issue.view",
    "design_change.view", "client_portal.view", "task.add_note", "task.comment",
    "message.send", "message.send_client", "message.broadcast",
})

PROJECT_LEADERSHIP: frozenset[str] = frozenset({
    "project.manage_members", "project.manage_reminders", "task.view",
    "task.create", "task.edit", "task.update_progress", "task.view_all",
    "task.review", "schedule.view", "schedule.edit", "site_visit.schedule",
    "site_report.submit", "site_report.verify", "issue.create", "issue.resolve",
    "owner_request.create", "owner_request.review", "design_change.propose",
    "cost_validation.review", "ifc.view", "ifc.upload", "ifc.manage_version",
    "document.upload", "ai.view_insights", "ai.review_insight",
    "ai.promote_insight", "project.manage_parties", "project.invite_external",
    "document.share_external", "project.view_all_disciplines",
    "field_evidence.submit", "field_evidence.verify", "ifc.compare",
    "ifc.review_finding", "ifc.review_suggestion", "ifc.download",
    "ifc.manage_link", "document.view", "site_report.view", "issue.view",
    "design_change.view", "task.add_note", "task.comment", "message.send",
    "message.send_client", "message.broadcast",
})

ENGINEERING: frozenset[str] = frozenset({
    "task.view", "task.update_progress", "task.review", "site_visit.schedule",
    "site_report.submit", "issue.create", "owner_request.review",
    "design_change.propose", "cost_validation.review", "design_change.approve",
    "ifc.view", "ifc.upload", "document.upload", "ai.view_insights",
    "ai.review_insight", "ai.promote_insight", "project.view_all_disciplines",
    "field_evidence.submit", "field_evidence.verify", "ifc.compare",
    "ifc.review_finding", "ifc.review_suggestion", "ifc.download",
    "ifc.manage_link", "document.view", "site_report.view", "issue.view",
    "design_change.view", "task.add_note", "task.comment", "message.send",
    "message.send_client",
})

# The client follows progress, milestones, site reports and photos. Engineering
# records (issues, design changes, documents, the model, AI findings) stay with
# the office; tasks and the detailed schedule are also hidden in the client view.
CLIENT: frozenset[str] = frozenset({
    "task.view", "task.view_all", "schedule.view", "owner_request.create",
    "site_report.view", "client_portal.view",
})

# An outside consultant reads the work they are asked to look at and discusses
# it. Internal records (issues, AI findings, costs) and site work stay internal.
EXTERNAL_REVIEWER: frozenset[str] = frozenset({
    "task.view", "task.review", "task.comment", "schedule.view", "document.view",
    "ifc.view", "ifc.download", "ifc.compare", "site_report.view",
    "design_change.view", "message.send",
})

LEGACY_CONSULTANT_GRANTS: frozenset[str] = frozenset({
    "task.view", "task.view_all", "task.review", "schedule.view", "issue.create",
    "ifc.view", "ai.view_insights", "ai.review_insight", "ifc.compare",
    "ifc.review_finding", "ifc.download", "document.view", "site_report.view",
    "issue.view", "design_change.view", "message.send",
})


@dataclass(frozen=True)
class RoleTemplate:
    code: str
    name_en: str
    name_ar: str
    scope: str
    is_internal_only: bool
    base: frozenset[str]
    extra: frozenset[str] = field(default_factory=frozenset)
    without: frozenset[str] = field(default_factory=frozenset)
    rank: int = 100
    undeletable: bool = False
    is_archived: bool = False
    description: str = ""

    def permissions(self) -> set[str]:
        granted = {code for code in self.base if code in BY_CODE}
        granted |= {code for code in self.extra if code in BY_CODE}
        granted -= self.without
        return granted


def _t(code, name_en, name_ar, scope, internal, base, *, extra=(), without=(),
       rank=100, undeletable=False, is_archived=False, description=""):
    return RoleTemplate(
        code, name_en, name_ar, scope, internal, frozenset(base or ()),
        frozenset(extra), frozenset(without), rank, undeletable, is_archived,
        description,
    )


_NO_REVIEW_AUTHORITY = ("task.review", "design_change.approve")


TEMPLATES: tuple[RoleTemplate, ...] = (
    _t("org_admin", "Office Administrator", "مدير النظام", SCOPE_ORG, True,
       OFFICE_ADMINISTRATION, extra=("agents.view",), rank=10, undeletable=True,
       description="Runs the platform for the office: accounts, roles and permissions."),
    _t("office_director", "General Manager", "المدير العام", SCOPE_BOTH, True,
       OFFICE_ADMINISTRATION, extra=("platform.work_in_all_projects",), rank=20,
       description="Office-level authority across every project."),
    _t("technical_director", "Technical Director", "المدير الفني", SCOPE_BOTH, True,
       OFFICE_ADMINISTRATION, extra=("platform.work_in_all_projects",),
       without=("platform.manage_users", "platform.manage_permissions", "project.delete"),
       rank=30,
       description="Technical authority across projects, without account administration."),

    _t("project_manager", "Project Manager", "مدير المشروع", SCOPE_BOTH, True,
       PROJECT_LEADERSHIP, extra=("agents.view", "cost_validation.submit"), rank=40,
       description="Runs a project: team, schedule, tasks and reviews."),

    _t("senior_engineer", "Senior Engineer", "مهندس أول", SCOPE_BOTH, True,
       ENGINEERING, without=("project.view_all_disciplines",), rank=50,
       description="Design and review authority within their disciplines."),
    _t("engineer", "Engineer", "مهندس", SCOPE_BOTH, True,
       ENGINEERING, rank=60,
       description="Design, coordination and technical work."),
    _t("site_engineer", "Site Engineer", "مهندس موقع", SCOPE_PROJECT, True,
       ENGINEERING, extra=("field_evidence.submit", "site_report.submit", "cost_validation.submit"), rank=70,
       description="Supervises work on site: reports, evidence and observations."),
    _t("bim_engineer", "BIM Engineer", "مهندس نمذجة", SCOPE_BOTH, True,
       ENGINEERING, extra=("ifc.upload", "ifc.manage_version"), rank=80,
       description="Owns the model: revisions, coordination and clash review."),
    _t("cad_technician", "CAD Technician", "فني رسم", SCOPE_BOTH, True,
       ENGINEERING, without=_NO_REVIEW_AUTHORITY, rank=90,
       description="Drawing production and technical drafting."),
    _t("surveyor", "Surveyor", "مساح", SCOPE_BOTH, True,
       ENGINEERING, extra=("field_evidence.submit",), without=_NO_REVIEW_AUTHORITY,
       rank=95,
       description="Setting out, measurement and survey records."),
    _t("document_controller", "Document Controller", "مسؤول الوثائق", SCOPE_BOTH, True,
       ENGINEERING,
       extra=("project.view_all_disciplines", "document.share_external", "document.upload"),
       without=_NO_REVIEW_AUTHORITY, rank=100,
       description="Custody of project documents, revisions and distribution."),
    _t("office_staff", "Administrative Staff", "موظف إداري", SCOPE_ORG, True,
       frozenset(), extra=("task.view",), rank=110,
       description="Office administration. Starts with read access only."),

    _t("client_representative", "Client Representative", "ممثل العميل",
       SCOPE_PROJECT, False, CLIENT, rank=200,
       description="The client's contact on this project."),
    _t("contractor_representative", "Main Contractor", "المقاول الرئيسي",
       SCOPE_PROJECT, False, ENGINEERING, extra=("cost_validation.submit",), rank=210,
       description="The main contractor's engineer on this project."),
    _t("subcontractor_representative", "Subcontractor", "مقاول من الباطن",
       SCOPE_PROJECT, False, ENGINEERING, rank=220,
       description="A subcontractor's engineer on this project."),
    _t("external_reviewer", "External Reviewer", "مراجع خارجي",
       SCOPE_PROJECT, False, EXTERNAL_REVIEWER, rank=230,
       description="An outside consultant reviewing work on this project."),

    _t("archived_field_staff", "Field Staff (archived)", "عامل ميداني (مؤرشف)",
       SCOPE_ORG, True, frozenset(), rank=900, is_archived=True,
       description="Retained for historical evidence only. Holds no permissions."),
)

BY_CODE_TEMPLATE: dict[str, RoleTemplate] = {item.code: item for item in TEMPLATES}

LEGACY_CONSULTANT_TEMPLATE = _t(
    "legacy_consultant", "Consultant (legacy)", "استشاري (سابق)",
    SCOPE_PROJECT, False, LEGACY_CONSULTANT_GRANTS, rank=910,
    description="Migrated from the retired Consultant role. Review and rename it.",
)


@dataclass(frozen=True)
class DisciplineTemplate:
    code: str
    name_en: str
    name_ar: str
    ifc_disciplines: tuple[str, ...]
    legacy_code: str | None = None
    rank: int = 100


DISCIPLINES: tuple[DisciplineTemplate, ...] = (
    DisciplineTemplate("architectural", "Architectural", "معماري",
                       ("ARCHITECTURAL",), "architectural", 10),
    DisciplineTemplate("structural", "Structural", "إنشائي",
                       ("STRUCTURAL",), None, 20),
    DisciplineTemplate("civil", "Civil", "مدني",
                       ("SITE_CIVIL", "STRUCTURAL"), "civil", 30),
    DisciplineTemplate("geotechnical", "Geotechnical", "جيوتقني",
                       ("SITE_CIVIL",), None, 40),
    DisciplineTemplate("mechanical", "Mechanical", "ميكانيكي",
                       ("MECHANICAL", "PLUMBING", "FIRE_PROTECTION"), "mechanical", 50),
    DisciplineTemplate("electrical", "Electrical", "كهربائي",
                       ("ELECTRICAL",), "electrical", 60),
    DisciplineTemplate("plumbing", "Plumbing", "صحي",
                       ("PLUMBING",), None, 70),
    DisciplineTemplate("fire_protection", "Fire Protection", "مكافحة الحريق",
                       ("FIRE_PROTECTION",), None, 80),
    DisciplineTemplate("mep", "MEP", "كهروميكانيك",
                       ("MECHANICAL", "ELECTRICAL", "PLUMBING", "FIRE_PROTECTION"),
                       None, 90),
    DisciplineTemplate("hvac", "HVAC", "تكييف وتهوية",
                       ("MECHANICAL",), None, 100),
    DisciplineTemplate("bim", "BIM", "نمذجة معلومات البناء", (), None, 110),
    DisciplineTemplate("survey", "Surveying", "مساحة", ("SITE_CIVIL",), None, 120),
    DisciplineTemplate("quantity_surveying", "Quantity Surveying", "حصر كميات",
                       (), None, 130),
    DisciplineTemplate("landscape", "Landscape", "تنسيق مواقع",
                       ("SITE_CIVIL",), None, 140),
    DisciplineTemplate("infrastructure", "Infrastructure", "بنية تحتية",
                       ("SITE_CIVIL",), None, 150),
    DisciplineTemplate("qa_qc", "QA/QC", "ضبط وتأكيد الجودة", (), None, 160),
)

DISCIPLINE_BY_CODE: dict[str, DisciplineTemplate] = {
    item.code: item for item in DISCIPLINES
}

LEGACY_DISCIPLINE_ALIASES: dict[str, str] = {
    "architect": "architectural",
    "architecture": "architectural",
    "structure": "structural",
    "mep_mechanical": "mechanical",
    "mep_electrical": "electrical",
    "firefighting": "fire_protection",
}


def discipline_code_for_legacy(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower().replace(" ", "_")
    normalized = LEGACY_DISCIPLINE_ALIASES.get(normalized, normalized)
    return normalized if normalized in DISCIPLINE_BY_CODE else None
