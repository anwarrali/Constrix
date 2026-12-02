"""The agents. Fixed set, declared here and nowhere else.

Five deterministic rule agents, plus the optional LLM-backed Project
Intelligence Agent (`AI_REASONING_AGENT_ENABLED`).

Each row states the whole of what an agent may do: the tools it holds, the
permission its caller needs, the engine name its findings carry, and the domain
events that should eventually wake it. Nothing is discovered at runtime.

The tool grants are deliberately narrow. An agent is given what its
responsibility needs and nothing more, so a prompt injection or a coding
mistake in one analyzer cannot reach data that agent was never meant to see —
the Schedule Risk Agent holds no document tools at all.
"""

from __future__ import annotations

from app.core.config import settings
from app.services.agents import analyzers, intelligence
from app.services.agents.contracts import AgentSpec

SITE_REPORT_AGENT = AgentSpec(
    name="site_report_agent",
    title="Site Report Agent",
    responsibility=(
        "Analyse filed site reports and field information for delays, recurring "
        "problems, missing detail and progress that conflicts with the task record."
    ),
    allowed_tools=("get_site_reports", "get_site_report", "get_tasks", "get_issues",
                   "get_project_status"),
    permission_code="site_report.submit",
    source_engine="SITE_REPORT_AGENT_V1",
    subscribes_to=("FIELD_SUBMISSION_CREATED", "FIELD_SUBMISSION_VERIFIED",
                   "SITE_REPORT_CREATED", "SITE_REPORT_REVIEWED"),
    analyzer=analyzers.site_report_agent,
)

DOCUMENT_CONSISTENCY_AGENT = AgentSpec(
    name="document_consistency_agent",
    title="Document Consistency Agent",
    responsibility=(
        "Establish which project documents are actually related, then check those "
        "for inconsistency, misfiling and content that cannot be verified."
    ),
    allowed_tools=("list_documents", "search_documents", "get_document", "query_project_knowledge"),
    permission_code="task.view",
    source_engine="DOCUMENT_CONSISTENCY_AGENT_V1",
    subscribes_to=("DOCUMENT_UPLOADED",),
    analyzer=analyzers.document_consistency_agent,
)

REVISION_IMPACT_AGENT = AgentSpec(
    name="revision_impact_agent",
    title="Revision Impact Agent",
    responsibility=(
        "When a model revision or design change appears, identify what it may affect "
        "— always with the evidence that links the two."
    ),
    allowed_tools=("analyze_ifc", "query_ifc", "get_design_changes", "get_tasks",
                   "search_documents", "get_findings"),
    permission_code="ifc.view",
    source_engine="REVISION_IMPACT_AGENT_V1",
    subscribes_to=("IFC_UPLOADED", "IFC_REVISION_CREATED", "DESIGN_CHANGE_CREATED"),
    analyzer=analyzers.revision_impact_agent,
)

RFI_AGENT = AgentSpec(
    name="rfi_agent",
    title="RFI Agent",
    responsibility=(
        "Track requests for information — which this platform records as design "
        "changes — for unanswered and overdue requests and recurring clarification areas."
    ),
    allowed_tools=("get_design_changes", "get_project_users", "search_documents",
                   "query_project_knowledge"),
    permission_code="design_change.propose",
    source_engine="RFI_AGENT_V1",
    subscribes_to=("DESIGN_CHANGE_CREATED", "CONSULTANT_REVIEW_COMPLETED"),
    analyzer=analyzers.rfi_agent,
)

SCHEDULE_RISK_AGENT = AgentSpec(
    name="schedule_risk_agent",
    title="Schedule Risk Agent",
    responsibility=(
        "Identify schedule risk on top of the platform's existing scheduling data: "
        "overdue, stalled, blocked and undated work. It does not recompute the "
        "critical path or reschedule anything."
    ),
    allowed_tools=("get_tasks", "get_project_status", "get_site_reports", "get_findings"),
    permission_code="schedule.view",
    source_engine="SCHEDULE_RISK_AGENT_V1",
    subscribes_to=("TASK_UPDATED", "TASK_PROGRESS_CHANGED", "TASK_COMPLETED"),
    analyzer=analyzers.schedule_risk_agent,
)

PROJECT_INTELLIGENCE_AGENT = AgentSpec(
    name="project_intelligence_agent",
    title="Project Intelligence Agent (AI)",
    responsibility=(
        "Read the whole project — tasks, site reports, issues, design changes and the "
        "specification passages retrieved from the document index — and report "
        "cross-source problems no single rule can see, each backed by verified quotes."
    ),
    allowed_tools=("get_project", "get_project_status", "get_tasks", "get_task",
                   "get_site_reports", "get_site_report", "get_issues",
                   "get_design_changes", "list_documents", "retrieve_passages",
                   "get_findings"),
    permission_code="ai.view_insights",
    source_engine="PROJECT_INTELLIGENCE_AGENT_V1",
    subscribes_to=("SITE_REPORT_CREATED", "FIELD_SUBMISSION_VERIFIED", "DOCUMENT_UPLOADED",
                   "DESIGN_CHANGE_CREATED", "TASK_PROGRESS_CHANGED", "IFC_REVISION_CREATED"),
    analyzer=intelligence.project_intelligence_agent,
)

#: The deterministic agents. Always on.
RULE_AGENTS: tuple[AgentSpec, ...] = (
    SITE_REPORT_AGENT,
    DOCUMENT_CONSISTENCY_AGENT,
    REVISION_IMPACT_AGENT,
    RFI_AGENT,
    SCHEDULE_RISK_AGENT,
)

#: The agents that run. The reasoning agent sends project data to the model
#: provider, so it joins only when an operator turns it on.
AGENTS: tuple[AgentSpec, ...] = RULE_AGENTS + (
    (PROJECT_INTELLIGENCE_AGENT,) if settings.AI_REASONING_AGENT_ENABLED else ()
)

BY_NAME: dict[str, AgentSpec] = {agent.name: agent for agent in AGENTS}


def agent_definitions() -> list[dict]:
    return [agent.as_definition() for agent in AGENTS]
