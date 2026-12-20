from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.ai.action_payload_contract import ACTION_CONTRACTS
from app.core.deps import user_has_project_access
from app.models.enums import UserStatus
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.schemas.voice_analysis import ActionRiskLevel, SuggestedActionType
from app.services.authorization import has_permission
from app.services.voice_action_policy import action_risk

TASKS = "tasks"
PROJECTS = "projects"
ISSUES = "issues"
REPORTS = "reports"
MESSAGING = "messaging"
REVIEWS = "reviews"
BUDGET = "budget"


@dataclass(frozen=True)
class Capability:
    action: SuggestedActionType
    category: str
    purpose: str
    examples: tuple[str, ...]
    permission_code: str
    needs_task: bool = False
    needs_issue: bool = False
    membership_flag: str | None = None
    requires_project_management: bool = False

    @property
    def required_fields(self) -> tuple[str, ...]:
        return ACTION_CONTRACTS[self.action].required

    @property
    def optional_fields(self) -> tuple[str, ...]:
        return ACTION_CONTRACTS[self.action].optional

    @property
    def risk(self) -> ActionRiskLevel:
        return action_risk(self.action)

    @property
    def is_destructive(self) -> bool:
        return self.action in DESTRUCTIVE


DESTRUCTIVE: frozenset[SuggestedActionType] = frozenset({
    SuggestedActionType.DELETE_TASK,
})


CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        SuggestedActionType.CREATE_PROJECT, PROJECTS,
        "create a new construction project",
        ("أنشئ مشروع جديد اسمه عمارة النور", "create a new project called Al Noor Building"),
        "platform.create_project",
    ),
    Capability(
        SuggestedActionType.CREATE_TASK, TASKS,
        "add a new task to the project",
        (
            "أنشئ مهمة لمهندس الكهرباء عشان يراجع المخططات",
            "ضيف مهمة جديدة اسمها فحص العزل",
            "create a task to inspect the waterproofing",
        ),
        "task.create",
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.START_TASK, TASKS,
        "start a task that has not begun",
        ("ابدأ المهمة السادسة", "بلشنا بمهمة الحفر", "start the excavation task"),
        "task.update_progress",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.UPDATE_TASK_PROGRESS, TASKS,
        "update how far along a task is",
        (
            "خلصنا نص المهمة السادسة",
            "المهمة تبعت الكهرباء صارت 70%",
            "the rebar task is at eighty percent",
        ),
        "task.update_progress",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.UPDATE_TASK_SCHEDULE, TASKS,
        "change when a task is due to start or finish",
        (
            "خلّي موعد المهمة السادسة الأسبوع الجاي",
            "المهمة تبعت الكهرباء تأخرت، خلّي موعدها يوم 15",
            "أجّل مهمة التكييف لبعد أسبوعين",
            "move the ductwork deadline to 15 September",
        ),
        "task.edit",
        needs_task=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.UPDATE_TASK_ASSIGNMENT, TASKS,
        "change who is responsible for a task",
        (
            "عيّن أحمد على المهمة تبعت المخططات",
            "خلّي مهمة الكهرباء على المهندس سامي",
            "assign the HVAC task to Layla",
        ),
        "task.edit",
        needs_task=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.UPDATE_TASK_PRIORITY, TASKS,
        "change a task's priority",
        (
            "غيّر أولوية هاي المهمة لعالية",
            "خلي أولوية مهمة التكييف حرجة",
            "make the electrical task low priority",
        ),
        "task.edit",
        needs_task=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.UPDATE_TASK_DETAILS, TASKS,
        "rename a task or change its description",
        (
            "غيّر اسم المهمة السادسة لطلب مواد الكهرباء",
            "ضيف على وصف المهمة إنها تشمل الطابق الثاني",
            "rename task six",
        ),
        "task.edit",
        needs_task=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.DELETE_TASK, TASKS,
        "delete a task from the project",
        ("احذف المهمة السادسة", "امسح مهمة التكييف", "delete the ductwork task"),
        "task.edit",
        needs_task=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.SUBMIT_TASK_FOR_REVIEW, TASKS,
        "send a finished task to the consultant for review",
        (
            "ارسل المهمة السادسة للمراجعة",
            "خلصنا المهمة وجاهزة لمراجعة الاستشاري",
            "submit the columns task for review",
        ),
        "task.update_progress",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.ADD_TASK_NOTE, TASKS,
        "add a note to a task",
        ("سجل ملاحظة على المهمة السادسة", "add a note to the excavation task"),
        "task.add_note",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.CREATE_ISSUE, ISSUES,
        "record a problem on site",
        (
            "سجل مشكلة إن المواد الكهربائية ما وصلت",
            "في مشكلة بالعزل بالطابق الثاني",
            "report an issue about the missing drawings",
        ),
        "issue.create",
    ),
    Capability(
        SuggestedActionType.UPDATE_ISSUE_STATUS, ISSUES,
        "resolve, close, reopen or progress an existing issue",
        (
            "المشكلة تبعت المواد انحلّت",
            "سكّر مشكلة العزل",
            "reopen the drawings issue",
        ),
        "issue.resolve",
        needs_issue=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.ASSIGN_ISSUE, ISSUES,
        "give an issue an owner",
        ("خلّي مشكلة المواد على أحمد", "assign the insulation issue to Sami"),
        "issue.resolve",
        needs_issue=True,
        requires_project_management=True,
    ),
    Capability(
        SuggestedActionType.CREATE_FIELD_SUBMISSION, REPORTS,
        "record what was done on site for the engineer to verify",
        ("خلصنا صب الأعمدة بالمنطقة B", "we finished the block work today"),
        "field_evidence.submit",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.CREATE_SITE_REPORT_DRAFT, REPORTS,
        "prepare a site report for today's work",
        (
            "ارفع تقرير موقع عن شغل اليوم",
            "بدي أرفع تقرير، خلصنا صب الأعمدة بالمنطقة B",
            "write up today's site report",
        ),
        "site_report.submit",
        membership_flag="is_site_engineer",
    ),
    Capability(
        SuggestedActionType.CREATE_DESIGN_CHANGE_REPORT, REPORTS,
        "report a design change for review",
        ("في تغيير بمسار الكهرباء", "report a design change on the duct routing"),
        "design_change.propose",
    ),
    Capability(
        SuggestedActionType.SEND_PROJECT_MESSAGE, MESSAGING,
        "send a message to someone on the project",
        (
            "ابعت رسالة للمهندس سامي واحكيله إن المواد تأخرت",
            "ابعت لأحمد إنه الاجتماع الساعة 10",
            "message the consultant about tomorrow's inspection",
        ),
        "message.send",
    ),
    Capability(
        SuggestedActionType.SEND_OWNER_UPDATE, MESSAGING,
        "send an update to the project owner",
        (
            "ابعت رسالة لصاحب المشروع واحكيله إن المواد تأخرت",
            "خبّر المالك إننا خلصنا الطابق الأول",
            "update the owner about the delay",
        ),
        "message.send_client",
    ),
    Capability(
        SuggestedActionType.CREATE_TASK_MESSAGE, MESSAGING,
        "post a message on a task's discussion",
        ("اكتب على المهمة السادسة إننا مستنيين المواد", "post on the task thread"),
        "task.comment",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.PREPARE_CONSULTANT_REVIEW, REVIEWS,
        "record a consultant's review decision",
        ("وافقت على المهمة السادسة", "reject the columns submission, cover is short"),
        "task.review",
        needs_task=True,
    ),
    Capability(
        SuggestedActionType.CREATE_COST_CLAIM, BUDGET,
        "record money spent on the project as a cost claim for certification",
        (
            "صرفت ألف دولار على الاسمنت",
            "اشترينا حديد بخمسة آلاف شيكل للطابق الثاني",
            "دفعنا أجور العمال اليوم 3000",
            "سجل مصروف 200 دولار على المواصلات",
            "خصم من البجت 1500 على البلوك",
            "we spent 2,000 dollars on rebar",
        ),
        "cost_validation.submit",
    ),
    Capability(
        SuggestedActionType.UPDATE_PROJECT_BUDGET, BUDGET,
        "change the project's total budget",
        (
            "خلي ميزانية المشروع مليونين دولار",
            "عدل البجت الكلي للمشروع ل 500 ألف",
            "زيد الميزانية لتصير 1.2 مليون",
            "set the project budget to 750,000",
        ),
        "project.edit",
    ),
)

BY_ACTION: dict[SuggestedActionType, Capability] = {
    item.action: item for item in CAPABILITIES
}


def capability_for(action: SuggestedActionType | str) -> Capability | None:
    try:
        return BY_ACTION.get(SuggestedActionType(action))
    except ValueError:
        return None


def _manages_this_project(db: Session, user: User, project_id) -> bool:
    project = db.get(Project, project_id)
    if project is None:
        return False
    if project.project_manager_id == user.id:
        return True
    return has_permission(db, user, "project.manage_members", project_id)


def _has_membership_flag(db: Session, user: User, project_id, flag: str) -> bool:
    membership = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user.id,
        ProjectMember.is_active == True,  # noqa: E712
    ).first()
    return bool(membership and getattr(membership, flag, False))


def is_available(
    db: Session, *, user: User, project_id, capability: Capability
) -> bool:
    if user.status != UserStatus.ACTIVE:
        return False
    if not user_has_project_access(db, user, project_id):
        return False
    if not has_permission(db, user, capability.permission_code, project_id) and not (
        # The cost claims page also accepts project editors.
        capability.action == SuggestedActionType.CREATE_COST_CLAIM
        and has_permission(db, user, "project.edit", project_id)
    ):
        return False
    if capability.requires_project_management and not _manages_this_project(
        db, user, project_id
    ):
        return False
    if capability.action == SuggestedActionType.CREATE_SITE_REPORT_DRAFT:
        from app.services import work_scope
        return work_scope.sees_all_tasks(db, user, project_id) or work_scope.is_site_engineer(db, user, project_id)
    if capability.membership_flag and not _has_membership_flag(
        db, user, project_id, capability.membership_flag
    ):
        return False
    return True


def available_capabilities(db: Session, *, user: User, project_id) -> list[Capability]:
    return [
        capability for capability in CAPABILITIES
        if is_available(db, user=user, project_id=project_id, capability=capability)
    ]


def render_catalogue(capabilities: list[Capability]) -> str:
    if not capabilities:
        return "This speaker currently has no executable capabilities. Answer questions only."
    lines = ["CAPABILITIES YOU MAY PROPOSE FOR THIS SPEAKER (nothing else is executable):"]
    for category in (PROJECTS, TASKS, ISSUES, REPORTS, MESSAGING, REVIEWS, BUDGET):
        group = [item for item in capabilities if item.category == category]
        if not group:
            continue
        lines.append(f"[{category}]")
        for capability in group:
            needs = []
            if capability.needs_task:
                needs.append("a task")
            if capability.needs_issue:
                needs.append("an issue")
            needs.extend(capability.required_fields)
            lines.append(
                f"- {capability.action.value}: {capability.purpose}."
                + (f" Needs: {', '.join(needs)}." if needs else "")
                + " People say it like: "
                + "; ".join(f'"{example}"' for example in capability.examples)
            )
    return "\n".join(lines)
