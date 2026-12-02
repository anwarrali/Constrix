"""Running the five project agents.

Deliberately small. The agents produce `AIInsight` rows, so everything after a
run — listing, filtering, reviewing, promoting a finding into an issue or a
task — is already served by `/ai-intelligence`. Adding a second review surface
here would have split the queue in two.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, user_has_project_access
from app.services.authorization import has_permission
from app.db.database import get_db
from app.models.user import User
from app.models.agent_run import AgentRun as AgentRunRecord
from app.models.domain_event_delivery import DomainEventDelivery
from app.services.agents import agent_definitions, available_agents, run_agent, run_all
from app.services.agents.orchestrator import orchestrate
from app.services.agents.subscriptions import TriggerType, event_subscription_map
from app.services.audit_service import record_audit
from app.services.authorization import require
from app.services.domain_event_worker import DEAD_LETTER, queue_health, retry_dead_letter

router = APIRouter(prefix="/projects/{project_id}/agents", tags=["Project Agents"])


def _require_agents_page(db: Session, user: User, project_id: uuid.UUID) -> None:
    """The Agents page is granted explicitly (`agents.view`), on top of access
    to the project. Every route here checks it, so hiding the menu entry is not
    what keeps the page closed."""
    if not user_has_project_access(db, user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    if not has_permission(db, user, "agents.view", project_id):
        raise HTTPException(status_code=403, detail="You do not have access to the Agents page")


def _require_event_operator(db: Session, user: User, project_id: uuid.UUID) -> None:
    if not user_has_project_access(db, user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    # Reusing the existing office-only review authority avoids inventing a
    # second permission solely for an operational recovery endpoint.
    require(db, user, "ai.review_insight", project_id)


@router.get("/event-queue")
def event_queue_health(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Project-scoped queue metrics; never returns event payloads."""
    _require_event_operator(db, current_user, project_id)
    return queue_health(db, project_id=project_id)


@router.get("/event-deliveries/dead-letter")
def list_dead_letter_deliveries(
    project_id: uuid.UUID,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_event_operator(db, current_user, project_id)
    rows = (
        db.query(DomainEventDelivery)
        .filter(
            DomainEventDelivery.project_id == project_id,
            DomainEventDelivery.status == DEAD_LETTER,
        )
        .order_by(DomainEventDelivery.updated_at.desc())
        .limit(min(max(limit, 1), 200))
        .all()
    )
    return {"deliveries": [
        {
            "id": str(row.id),
            "eventId": str(row.event_id),
            "handler": row.handler_name,
            "handlerVersion": row.handler_version,
            "attemptCount": row.attempt_count,
            "errorCode": row.last_error_code,
            "completedAt": row.completed_at.isoformat() if row.completed_at else None,
        }
        for row in rows
    ]}


@router.post("/event-deliveries/{delivery_id}/retry")
def retry_event_delivery(
    project_id: uuid.UUID,
    delivery_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_event_operator(db, current_user, project_id)
    try:
        delivery = retry_dead_letter(
            db, project_id=project_id, delivery_id=delivery_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    record_audit(
        db,
        actor_id=current_user.id,
        action="domain_event_delivery_retried",
        entity_type="domain_event_delivery",
        entity_id=delivery.id,
        project_id=project_id,
        details={
            "eventId": str(delivery.event_id),
            "handler": delivery.handler_name,
            "handlerVersion": delivery.handler_version,
        },
    )
    db.commit()
    return {
        "id": str(delivery.id),
        "status": delivery.status,
        "attemptCount": delivery.attempt_count,
    }


@router.get("")
def list_agents(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The agents this caller may run here, and the full catalogue for reference."""
    _require_agents_page(db, current_user, project_id)
    return {
        "available": available_agents(db, user=current_user, project_id=project_id),
        "catalogue": agent_definitions(),
    }


@router.post("/{agent_name}/run")
def run_one(
    project_id: uuid.UUID,
    agent_name: str,
    persist: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run one agent. Findings are stored for review, never acted on."""
    _require_agents_page(db, current_user, project_id)
    result = run_agent(db, user=current_user, project_id=project_id, name=agent_name, persist=persist)
    if not result.ok:
        raise HTTPException(
            status_code=403 if result.error_code == "FORBIDDEN" else 404
            if result.error_code == "UNKNOWN_AGENT" else 500,
            detail=result.error,
        )
    payload = result.as_json()
    if persist and agent_name == "project_intelligence_agent":
        # The reasoning agent exists to reach the people who must act, so a
        # manual run routes its findings exactly as an event-started run does:
        # notification policy first, then discipline/responsibility routing.
        from types import SimpleNamespace
        from app.services.agents.event_subscriber import _analysis_principal, notify_for_findings
        principal = _analysis_principal(db, project_id) or current_user
        payload["notified"] = notify_for_findings(
            db, project_id=project_id, report=SimpleNamespace(ran=[payload]), recipient=principal,
        )
    if persist:
        db.commit()
    return payload


@router.post("/run")
def run_every_agent(
    project_id: uuid.UUID,
    persist: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run every agent this caller may run."""
    _require_agents_page(db, current_user, project_id)
    result = {"runs": [item.as_json() for item in run_all(
        db, user=current_user, project_id=project_id, persist=persist,
    )]}
    if persist:
        db.commit()
    return result


@router.post("/orchestrate")
def orchestrate_agents(
    project_id: uuid.UUID,
    persist: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run every agent this caller may run, as one governed pass.

    Each agent is isolated: one failing leaves the others' results intact, and
    the response reports ran / skipped / failed separately so a skip is never
    mistaken for a failure.
    """
    _require_agents_page(db, current_user, project_id)
    report = orchestrate(
        db, user=current_user, project_id=project_id,
        trigger_type=TriggerType.MANUAL, persist=persist,
    ).as_json()
    if persist:
        db.commit()
    return report


@router.get("/runs")
def list_agent_runs(
    project_id: uuid.UUID,
    agent_name: str | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The run history: which agent ran, why, what it called, what it produced."""
    _require_agents_page(db, current_user, project_id)
    query = db.query(AgentRunRecord).filter(AgentRunRecord.project_id == project_id)
    if agent_name:
        query = query.filter(AgentRunRecord.agent_name == agent_name)
    runs = query.order_by(AgentRunRecord.created_at.desc()).limit(min(limit, 200)).all()
    from app.services.insight_access import can_read_insight
    from app.models.ifc import AIInsight
    runs = [r for r in runs if all((i := db.get(AIInsight, key)) is not None and can_read_insight(db,current_user,i)
                                  for key in r.insight_ids_json)]
    return {"runs": [
        {
            "id": str(run.id), "agent": run.agent_name, "status": run.status,
            "triggerType": run.trigger_type, "triggerReason": run.trigger_reason,
            "findingCount": run.finding_count, "findingCodes": run.finding_codes_json,
            "highestConfidence": run.highest_confidence,
            "toolCalls": run.tool_calls_json, "insightIds": run.insight_ids_json,
            "durationMs": run.duration_ms, "errorCode": run.error_code, "error": run.error,
            "createdAt": run.created_at.isoformat() if run.created_at else None,
        }
        for run in runs
    ]}


@router.get("/subscriptions")
def list_subscriptions(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Which domain events would wake which agents, and whether they will.

    Committed events are routed through the versioned durable handler registry.
    Agent deliveries are materialized only while automatic analysis is enabled;
    the worker itself has a separate rollout flag. A client showing this map
    needs to distinguish declared subscriptions from active processing.
    """
    _require_agents_page(db, current_user, project_id)
    enabled = settings.AGENT_AUTO_ANALYSIS_ENABLED
    return {
        "subscriptions": event_subscription_map(),
        "automaticAnalysisEnabled": enabled,
        "domainEventWorkerEnabled": settings.DOMAIN_EVENT_WORKER_ENABLED,
        "note": (
            "These events trigger analysis automatically on this server."
            if enabled
            else (
                "Declared subscriptions. Automatic analysis is switched off "
                "(AGENT_AUTO_ANALYSIS_ENABLED), so agents run only when requested."
            )
        ),
    }
