from __future__ import annotations

import hashlib
import json
import logging
from time import perf_counter
from dataclasses import dataclass, field

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.core.deps import user_has_project_access
from app.models.enums import UserStatus
from app.models.ifc import AIInsight
from app.models.user import User
from app.services.agents.context import AgentContext, ToolReadFailure
from app.services.agents.contracts import AgentFinding, Certainty, json_safe
from app.services.agents.registry import AGENTS, BY_NAME
from app.services.ai_traceability_service import register_insight_source
from app.services.authorization import has_permission

from app.services.insight_contract import ACTIVE_STATUSES, severity as normalized_severity

logger = logging.getLogger(__name__)

AGENT_CATEGORY = "AGENT_FINDING"


@dataclass
class AgentRun:
    agent: str
    ok: bool
    findings: list[AgentFinding] = field(default_factory=list)
    stored_insight_ids: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    error_code: str | None = None
    error: str | None = None
    duration_ms: int | None = None
    completeness: str = "COMPLETE"
    coverage_reasons: list[str] = field(default_factory=list)

    def as_json(self) -> dict:
        payload = {
            "agent": self.agent, "ok": self.ok,
            "completeness": self.completeness if self.ok else "FAILED",
            "coverageReasons": self.coverage_reasons,
            "findingCount": len(self.findings),
            "findings": [
                {
                    "code": item.code, "certainty": item.certainty.value,
                    "severity": item.severity, "confidence": item.confidence,
                    "title": item.title, "description": item.description,
                    "reason": item.reason, "recommendedAction": item.recommended_action,
                    "requiresConfirmation": item.requires_confirmation,
                    "evidence": [source.as_json() for source in item.evidence],
                    "affected": item.affected,
                }
                for item in self.findings
            ],
            "storedInsightIds": self.stored_insight_ids,
            "toolCalls": self.tool_calls,
            "durationMs": self.duration_ms,
        }
        if not self.ok:
            payload["errorCode"] = self.error_code
            payload["error"] = self.error
        return payload


def available_agents(db: Session, *, user: User, project_id) -> list[dict]:
    if not user_has_project_access(db, user, project_id):
        return []
    return [
        agent.as_definition() for agent in AGENTS
        if has_permission(db, user, agent.permission_code, project_id)
    ]


AGGREGATE_CONDITIONS = {"SCHEDULE_TASKS_OVERDUE", "SCHEDULE_TASKS_STALLED", "SCHEDULE_TASKS_BLOCKED",
                 "SCHEDULE_TASKS_UNDATED", "SCHEDULE_NO_DATES", "SITE_REPORTED_DELAYS",
                 "SITE_REPORTS_MISSING_CONTENT", "RFI_OVERDUE", "RFI_AWAITING_RESPONSE",
                 "DOCUMENT_TYPE_DISAGREEMENT", "DOCUMENT_REQUIREMENTS_RETRIEVED",
                 "SCHEDULE_SITE_DELAYS_NOT_REFLECTED"}

def _fingerprint(agent: str, project_id, finding: AgentFinding) -> str:
    def canonical(value):
        if isinstance(value, dict):
            return {k: canonical(v) for k, v in sorted(value.items())}
        if isinstance(value, (list, tuple)):
            return sorted((canonical(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True))
        return value
    scope = finding.identity_key or ("project" if finding.code in AGGREGATE_CONDITIONS else canonical(finding.affected))
    payload = json.dumps({"agent": agent, "project": str(project_id), "code": finding.code,
                          "condition": scope}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def run_agent(db: Session, *, user: User, project_id, name: str, persist: bool = True) -> AgentRun:
    agent = BY_NAME.get(name)
    if agent is None:
        return AgentRun(name, ok=False, error_code="UNKNOWN_AGENT",
                        error=f"No agent named {name!r}")
    if user.status != UserStatus.ACTIVE:
        return AgentRun(name, ok=False, error_code="FORBIDDEN",
                        error="An active account is required")
    if not user_has_project_access(db, user, project_id):
        return AgentRun(name, ok=False, error_code="FORBIDDEN",
                        error="You do not have access to this project")
    if not has_permission(db, user, agent.permission_code, project_id):
        return AgentRun(name, ok=False, error_code="FORBIDDEN",
                        error=f"The {agent.permission_code} permission is required to run {agent.title}")

    context = AgentContext(db=db, user=user, project_id=project_id, agent=agent)
    started = perf_counter()
    try:
        findings = list(agent.analyzer(context))
    except ToolReadFailure as exc:
        return AgentRun(name, ok=False, tool_calls=context.calls, completeness="FAILED",
                        error_code="DATA_RETRIEVAL_FAILED", error=str(exc))
    except Exception:
        logger.exception("[Agents] %s analysis failed", name)
        return AgentRun(name, ok=False, tool_calls=context.calls,
                        error_code="AGENT_FAILED", error="The agent could not complete",
                        duration_ms=int((perf_counter() - started) * 1000))

    run = AgentRun(name, ok=True, findings=findings, tool_calls=context.calls)
    for call in context.calls:
        if not call["ok"] or call.get("coverage", {}).get("complete") is False:
            run.coverage_reasons.append(f"{call['tool']}: refused, failed or truncated source coverage")
    reports = next((c.get("coverage", {}).get("returned", 0) for c in context.calls
                    if c["tool"] == "get_site_reports"), 0)
    detailed = sum(c["tool"] == "get_site_report" and c["ok"] for c in context.calls)
    if reports > detailed:
        run.coverage_reasons.append("Only a subset of report bodies was inspected")
    if run.coverage_reasons:
        run.completeness = "PARTIAL"
    if persist:
        try:
            with db.begin_nested():
                for finding in findings:
                    run.stored_insight_ids.append(str(_store(db, agent, project_id, finding).id))
                db.flush()
        except Exception:
            logger.exception("[Agents] %s could not store its findings", name)
            run.ok = False
            run.error_code = "PERSIST_FAILED"
            run.error = "The agent produced findings but they could not be stored"
            run.stored_insight_ids = []
    run.duration_ms = int((perf_counter() - started) * 1000)
    return run


def _message_key(finding: AgentFinding) -> str | None:
    return f"AGENT_{finding.code}"[:80] if finding.message_params is not None else None


def _store(db: Session, agent, project_id, finding: AgentFinding) -> AIInsight:
    fingerprint = _fingerprint(agent.name, project_id, finding)
    lock_key = int(fingerprint[:15], 16)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    insight = db.query(AIInsight).filter(AIInsight.fingerprint == fingerprint).with_for_update().first()
    if insight is None:
        legacy = hashlib.sha256(json.dumps({"agent": agent.name, "project": str(project_id),
            "code": finding.code, "affected": finding.affected}, sort_keys=True).encode()).hexdigest()
        insight = db.query(AIInsight).filter(AIInsight.fingerprint == legacy).with_for_update().first()
        if insight is None and finding.code in AGGREGATE_CONDITIONS:
            candidates = db.query(AIInsight).filter(
                AIInsight.project_id == project_id, AIInsight.source_engine == agent.source_engine,
                AIInsight.insight_type == finding.code,
            ).order_by(AIInsight.created_at).with_for_update().all()
            if candidates:
                insight = next((i for i in candidates if i.applied_entity_id), candidates[0])
                for duplicate in candidates:
                    if duplicate.id != insight.id and duplicate.status in {"NEW", "OPEN"}:
                        duplicate.status = "OUTDATED"
                        duplicate.review_note = "Superseded by canonical condition identity; original evidence retained."
        if insight is not None:
            insight.fingerprint = fingerprint
    evidence_json = {
        **finding.as_evidence_json(),
        "agent": agent.name,
        "agentTitle": agent.title,
    }
    if not insight:
        insight = AIInsight(
            project_id=project_id, fingerprint=fingerprint,
            insight_type=finding.code, category=AGENT_CATEGORY,
            severity=normalized_severity(finding.severity), confidence=finding.confidence,
            title=finding.title, description=finding.description,
            reason=finding.reason, recommended_action=finding.recommended_action,
            potential_impact=finding.potential_impact,
            evidence_json=evidence_json, affected_json=finding.affected,
            related_task_ids_json=list(finding.related_task_ids),
            related_issue_ids_json=list(finding.related_issue_ids),
            source_engine=agent.source_engine, status="NEW",
            message_key=_message_key(finding), message_params_json=json_safe(finding.message_params or {}),
        )
        db.add(insight)
        db.flush()
    elif insight.status in ACTIVE_STATUSES:
        insight.severity = normalized_severity(finding.severity)
        insight.title = finding.title
        insight.confidence = finding.confidence
        insight.description = finding.description
        insight.reason = finding.reason
        insight.recommended_action = finding.recommended_action
        insight.potential_impact = finding.potential_impact
        insight.evidence_json = evidence_json
        insight.affected_json = finding.affected
        insight.related_task_ids_json = list(finding.related_task_ids)
        insight.related_issue_ids_json = list(finding.related_issue_ids)
        insight.message_key = _message_key(finding)
        insight.message_params_json = json_safe(finding.message_params or {})

    if insight.status not in ACTIVE_STATUSES:
        return insight
    for source in finding.evidence:
        try:
            register_insight_source(
                db, insight, source_type=source.source_type,
                source_id=source.source_id, label=source.label,
            )
        except Exception:
            logger.exception("[Agents] source registration failed for %s", source.source_id)
    return insight


def run_all(db: Session, *, user: User, project_id, persist: bool = True) -> list[AgentRun]:
    return [
        run_agent(db, user=user, project_id=project_id, name=definition["name"], persist=persist)
        for definition in available_agents(db, user=user, project_id=project_id)
    ]
