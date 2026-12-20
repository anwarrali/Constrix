from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Permission:
    code: str
    group: str
    label: str
    description: str
    project_scoped: bool = True
    admin_locked: bool = False
    office_only: bool = False
    never_external: bool = False
    registry: bool = False
    aliases: tuple[str, ...] = field(default=())


def _p(code, group, label, description, *, project_scoped=True,
       admin_locked=False, office_only=False, never_external=False, registry=False):
    return Permission(code, group, label, description,
                      project_scoped=project_scoped, admin_locked=admin_locked,
                      office_only=office_only,
                      never_external=never_external or False,
                      registry=registry)


CATALOGUE: tuple[Permission, ...] = (
    _p("platform.manage_users", "platform", "Manage user accounts",
       "Create, edit, activate and deactivate accounts.",
       project_scoped=False, admin_locked=True),
    _p("platform.manage_permissions", "platform", "Manage permissions",
       "Change what roles and people are allowed to do.",
       project_scoped=False, admin_locked=True),
    _p("platform.create_project", "platform", "Create projects",
       "Open a new project on the platform.", project_scoped=False),
    _p("platform.view_all_projects", "platform", "See every project",
       "List every project and manage its details, team and parties without being a member. "
       "Does not open the project's tasks, documents, models or reports.",
       project_scoped=False),
    _p("platform.work_in_all_projects", "platform", "Work in every project",
       "Open the tasks, documents, models and reports of any project without being on its team.",
       project_scoped=False),

    _p("project.manage_members", "project", "Manage the project team",
       "Add or remove people from a project and set their role on it.",
       office_only=True, never_external=True, registry=True),
    _p("project.edit", "project", "Edit project details",
       "Change project information, dates and settings.", office_only=True, never_external=True,
       registry=True),
    _p("project.manage_reminders", "project", "Configure reminders",
       "Set reminder intervals, quiet hours and escalation."),
    _p("project.delete", "project", "Delete a project",
       "Permanently delete a project and everything recorded against it.", office_only=True, never_external=True,
       registry=True),

    _p("task.view", "tasks", "View tasks", "See the project task list."),
    _p("task.create", "tasks", "Create tasks", "Add new tasks to a project.",
       office_only=True),
    _p("task.edit", "tasks", "Edit tasks", "Change task details and assignment.",
       office_only=True),
    _p("task.update_progress", "tasks", "Update task progress",
       "Record progress and submit work for review."),
    _p("task.view_all", "tasks", "See every task",
       "See the project's whole task list, not only your own work."),
    _p("task.review", "tasks", "Review submitted work",
       "Approve, reject or request rework on submitted task work.", office_only=True, never_external=True),
    _p("schedule.view", "schedule", "View the schedule",
       "Open the Gantt, critical path and delay analysis."),
    _p("schedule.edit", "schedule", "Change the schedule",
       "Shift planned dates and cascade the effect downstream.",
       office_only=True),

    _p("site_visit.schedule", "field", "Schedule site visits",
       "Book a site visit and notify its participants."),
    _p("site_report.submit", "field", "Submit site reports",
       "File a daily or visit site report."),
    _p("site_report.verify", "field", "Verify site reports",
       "Approve or reject a submitted site report.", office_only=True, never_external=True),
    _p("issue.create", "field", "Raise issues", "Open a project issue."),
    _p("issue.resolve", "field", "Resolve issues", "Close or resolve a project issue.", office_only=True),

    _p("owner_request.create", "requests", "Submit client requests",
       "Raise a request on behalf of the client."),
    _p("owner_request.review", "requests", "Answer client requests",
       "Respond to, accept or reject a client request."),
    _p("design_change.propose", "requests", "Propose design changes",
       "Turn an accepted request into a proposed design change."),
    _p("cost_validation.submit", "requests", "Submit cost claims",
       "Record money spent on the project as a claim for certification."),
    _p("cost_validation.review", "requests", "Review cost validations",
       "Approve or reject a submitted cost validation.",
       office_only=True, never_external=True),
    _p("design_change.approve", "requests", "Approve design changes",
       "Give a design change its official approval.", office_only=True, never_external=True),

    _p("ifc.view", "models", "View IFC models", "Open models, hierarchy and properties."),
    _p("ifc.upload", "models", "Upload IFC models", "Add a new model revision."),
    _p("ifc.manage_version", "models", "Manage model versions",
       "Activate, supersede or remove a model revision."),
    _p("document.upload", "models", "Upload documents", "Add drawings and documents."),

    _p("ai.view_insights", "ai", "View AI insights", "Read AI findings and suggestions."),
    _p("ai.review_insight", "ai", "Act on AI insights",
       "Acknowledge, dismiss or resolve an AI insight.",
       office_only=True, never_external=True),
    _p("ai.promote_insight", "ai", "Turn an AI insight into work",
       "Create a formal issue or task from an AI insight.",
       office_only=True, never_external=True),
    _p("agents.view", "ai", "Use the Agents page",
       "Open the project Agents page, run the agents and read their run history.",
       office_only=True),

    _p("org.manage_roles", "platform", "Manage roles",
       "Create, rename and delete roles, and choose what each one may do.", project_scoped=False, admin_locked=True),
    _p("org.manage_disciplines", "platform", "Manage disciplines",
       "Maintain the office's list of engineering disciplines.",
       project_scoped=False),
    _p("org.manage_settings", "platform", "Manage office settings",
       "Change office details, branding and report templates.",
       project_scoped=False),

    _p("project.manage_parties", "project", "Manage project parties",
       "Record the client, contractors and other external parties on a project.", office_only=True, never_external=True,
       registry=True),
    _p("project.invite_external", "project", "Give external people access",
       "Grant someone outside the office access to this project.",
       office_only=True, never_external=True, registry=True),
    _p("document.share_external", "models", "Share documents externally",
       "Make a document readable by an external party on this project.", office_only=True, never_external=True),
    _p("project.view_all_disciplines", "models", "See work in every discipline",
       "Read the project's documents, reports and issues without discipline narrowing."),

    _p("field_evidence.submit", "field", "Submit field evidence",
       "Record photos, notes and voice observations from site."),
    _p("field_evidence.verify", "field", "Verify field evidence",
       "Confirm or reject a submitted field evidence package.",
       office_only=True, never_external=True),

    _p("ifc.compare", "models", "Compare model versions",
       "Open a comparison between two revisions of a model."),
    _p("ifc.review_finding", "models", "Review coordination findings",
       "Act on a clash or coordination finding."),
    _p("ifc.review_suggestion", "models", "Review model suggestions",
       "Accept or dismiss a suggestion raised against the model."),
    _p("ifc.download", "models", "Download model files",
       "Download the original IFC file."),
    _p("ifc.manage_link", "models", "Link model elements to work",
       "Connect a model element to a task, issue or document."),

    _p("document.view", "models", "Open project documents",
       "See the project's document library, scoped to what you may read."),
    _p("site_report.view", "field", "Open site reports",
       "See the project's site reports, scoped to what you may read."),
    _p("issue.view", "field", "Open project issues",
       "See the project's issue register, scoped to what you may read."),
    _p("design_change.view", "requests", "Open design changes",
       "See the project's design changes, scoped to what you may read."),

    _p("client_portal.view", "requests", "Open the client portal",
       "See the executive project overview prepared for the client."),

    _p("task.add_note", "tasks", "Add notes to tasks",
       "Record a note against a task."),
    _p("task.comment", "tasks", "Post on a task discussion",
       "Write in a task's discussion thread."),
    _p("message.send", "requests", "Send project messages",
       "Message another participant on the project."),
    _p("message.send_client", "requests", "Send client updates",
       "Send an update to the project's client."),
    _p("message.broadcast", "requests", "Message the whole project",
       "Start project group conversations and send announcements to the project.", office_only=True),
)

BY_CODE: dict[str, Permission] = {item.code: item for item in CATALOGUE}
GROUPS: tuple[str, ...] = tuple(dict.fromkeys(item.group for item in CATALOGUE))


def is_known(code: str) -> bool:
    return code in BY_CODE


PREREQUISITES: dict[str, str] = {
    "task.edit": "Covers editing, assigning, deleting and reordering tasks.",
    "task.update_progress": "Only on tasks assigned to the person.",
    "task.review": "Tasks the person is the named reviewer for, or any task if they also hold Edit tasks.",
    "task.comment": "Also needs View tasks, on tasks the person can see.",
    "schedule.edit": "Covers milestones, task dependencies and shifting dates.",
    "project.delete": "Permanent. Deletes the project and everything recorded against it.",
    "project.invite_external": "Also needs Manage the project team.",
    "document.share_external": "Only documents the person can read. Never available to outside parties.",
    "message.send": "Starting a conversation. Replying to one the person is in needs no permission.",
    "message.send_client": "Also needs Send project messages.",
    "ifc.upload": "Below Manage model versions, also needs the engineer-upload feature switch.",
    "issue.resolve": "Also covers editing and reassigning other people's issues.",
}

PROJECT_SCOPE_NOTE = "Takes effect only on projects the person can open."
