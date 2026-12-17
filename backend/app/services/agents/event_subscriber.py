from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_governance import DomainEvent
from app.models.enums import NotificationType, UserStatus
from app.models.ifc import AIInsight
from app.models.project import Project
from app.models.user import User
from app.services.agents import finding_routing
from app.services.agents.notification_policy import compose_message, decide_notification
from app.services.agents.orchestrator import orchestrate_for_event
from app.services.agents.subscriptions import agents_for_event
from app.services.notification_service import notify_users

logger = logging.getLogger(__name__)

SETTLED_STATUSES = frozenset({"RESOLVED", "DISMISSED", "FALSE_POSITIVE", "ACTIONED"})


def _analysis_principal(db: Session, project_id) -> User | None:
    project = db.get(Project, project_id)
    if not project or not project.project_manager_id:
        return None
    manager = db.get(User, project.project_manager_id)
    if not manager or manager.status != UserStatus.ACTIVE:
        return None
    return manager


def handle_event(db: Session, event: DomainEvent) -> dict:
    if not settings.AGENT_AUTO_ANALYSIS_ENABLED:
        return {"ran": False, "reason": "AGENT_AUTO_ANALYSIS_ENABLED is off"}

    subscribed = agents_for_event(event.event_type)
    if not subscribed:
        return {"ran": False, "reason": f"No agent subscribes to {event.event_type}"}

    principal = _analysis_principal(db, event.project_id)
    if principal is None:
        return {
            "ran": False,
            "reason": (
                "This project has no active assigned Project Manager, so there is no "
                "accountable authority for an automatic analysis to run under."
            ),
        }

    from app.models.agent_run import AgentRun as AgentRunRecord
    from app.services.agents.subscriptions import EVENT_COOLDOWN
    from app.services.jobs.deferred import RetryLater
    from datetime import datetime, timezone
    if db.info.get("agent_event_transaction"):
        due = []
        for name in subscribed:
            prior_event = db.query(AgentRunRecord).filter(
                AgentRunRecord.project_id == event.project_id,
                AgentRunRecord.agent_name == name,
                AgentRunRecord.trigger_event_id == event.id,
            ).first()
            recent = db.query(AgentRunRecord).filter(
                AgentRunRecord.project_id == event.project_id,
                AgentRunRecord.agent_name == name,
                AgentRunRecord.status.in_(["SUCCEEDED", "PARTIAL"]),
            ).order_by(AgentRunRecord.created_at.desc()).first()
            if recent and not prior_event:
                when = recent.created_at + EVENT_COOLDOWN
                if when > datetime.now(timezone.utc):
                    due.append(when)
        if due:
            raise RetryLater(max(due))
        db.info["agent_event_replay"] = True

    report = orchestrate_for_event(
        db, user=principal, project_id=event.project_id,
        event_type=event.event_type, event_id=event.id,
        reason=f"{event.event_type} on {event.entity_type}",
    )
    notified = notify_for_findings(db, project_id=event.project_id, report=report,
                                   recipient=principal)
    return {
        "ran": True, "agentsRun": len(report.ran), "agentsSkipped": len(report.skipped),
        "agentsFailed": len(report.failed), "findingCount": report.finding_count,
        "notified": notified, "principal": str(principal.id),
    }


def notify_for_findings(db: Session, *, project_id, report, recipient: User) -> int:
    sent = 0
    for run in report.ran:
        for insight_id in run.get("storedInsightIds", []):
            insight = db.get(AIInsight, insight_id)
            if insight is None or insight.status in SETTLED_STATUSES:
                continue
            evidence = insight.evidence_json or {}
            decision = decide_notification(
                certainty=evidence.get("certainty", "DETECTED"),
                confidence=insight.confidence or 0.0,
                severity=insight.severity or "LOW",
            )
            if not decision.notify:
                continue
            claims = evidence.get("claims") or []
            location = (insight.affected_json or {}).get("storey") or None
            recipients = finding_routing.resolve(
                db, project_id=project_id, insight=insight, principal=recipient,
            )
            created = notify_users(
                db,
                user_ids=sorted(recipients.user_ids, key=str),
                title=insight.title,
                message=compose_message(
                    finding_title=insight.title,
                    description=insight.description or "",
                    severity=insight.severity or "LOW",
                    confidence=insight.confidence or 0.0,
                    recommended_action=insight.recommended_action or "",
                    agent_title=evidence.get("agentTitle") or "Project analysis",
                    location=location,
                    evidence_count=len(claims),
                ),
                notification_type=NotificationType.SYSTEM,
                category=decision.category,
                priority=decision.priority,
                project_id=project_id,
                entity_type="AI_INSIGHT",
                entity_id=insight.id,
                requires_action=decision.requires_action,
                action_url=f"/projects/{project_id}/ai-intelligence?insight={insight.id}",
                dedupe_key=f"agent-finding:{insight.id}",
                message_key="AI_FINDING",
                message_params={
                    **(insight.message_params_json or {}),
                    "insightKey": insight.message_key,
                    "agent": evidence.get("agent"),
                    "severity": insight.severity or "LOW",
                    "confidence": int(round((insight.confidence or 0.0) * 100)),
                    "evidenceCount": len(claims),
                    "ar": (insight.affected_json or {}).get("ar") or None,
                },
            )
            sent += len(created or [])
    return sent


def safe_handle_event(db: Session, event: DomainEvent) -> None:
    try:
        handle_event(db, event)
    except Exception:
        logger.exception(
            "[Agents] automatic analysis failed for %s on project %s",
            event.event_type, event.project_id,
        )
