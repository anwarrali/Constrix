from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.ai_governance import DomainEvent
from app.models.enums import NotificationType, TaskStatus
from app.models.field_submission import FieldSubmission
from app.models.ifc import AIInsight, IFCElement, IFCModelVersion
from app.models.notification import Notification
from app.models.project import Project
from app.models.task import Task
from app.services.domain_event_contracts import (
    CURRENT_EVENT_SCHEMA_VERSION,
    EventEnvelope,
    PROJECT_INTERNAL,
    validate_event_identity,
    validate_event_payload,
)


IMPORTANT_EVENTS = {
    "TASK_CREATED", "TASK_UPDATED", "TASK_PROGRESS_CHANGED", "TASK_COMPLETED",
    "ISSUE_CREATED", "DESIGN_CHANGE_CREATED", "FIELD_SUBMISSION_CREATED",
    "FIELD_SUBMISSION_VERIFIED", "CONSULTANT_REVIEW_COMPLETED", "IFC_UPLOADED",
    "IFC_REVISION_CREATED", "DOCUMENT_UPLOADED", "PROJECT_STRUCTURE_CHANGED",
    "AI_ACTION_REVERTED", "SITE_REPORT_CREATED", "SITE_REPORT_REVIEWED",
}


def emit_domain_event(
    db: Session,
    *,
    project_id: UUID,
    event_type: str,
    entity_type: str,
    entity_id: UUID,
    actor_user_id: UUID | None,
    payload: dict | None = None,
    correlation_id: str | None = None,
    idempotency_key: str | None = None,
    entity_version: str | None = None,
    causation_id: UUID | None = None,
    changed_fields: list[str] | None = None,
) -> DomainEvent:
    validate_event_identity(event_type, entity_type)
    safe_payload = validate_event_payload(event_type, payload)
    key = idempotency_key or f"{event_type}:{entity_id}:{uuid4().hex}"
    lock = int(hashlib.sha256(f"{project_id}:{key}".encode()).hexdigest()[:15], 16)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock})
    existing = db.query(DomainEvent).filter(
        DomainEvent.project_id == project_id,
        DomainEvent.idempotency_key == key,
    ).first()
    if existing:
        return existing
    event = DomainEvent(
        project_id=project_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        entity_version=entity_version,
        actor_user_id=actor_user_id,
        schema_version=CURRENT_EVENT_SCHEMA_VERSION,
        correlation_id=correlation_id or key,
        causation_id=causation_id,
        idempotency_key=key,
        changed_fields_json=changed_fields or [],
        payload_json=safe_payload,
        sensitivity=PROJECT_INTERNAL,
        status="PENDING",
    )
    db.add(event)
    db.flush()
    # Reconstructing the public envelope here validates column lengths, UUIDs,
    # schema version and changed-fields semantics before the caller commits.
    # No handler is called and this function never owns the transaction.
    EventEnvelope.from_record(event)
    return event


def process_event(db: Session, event: DomainEvent) -> None:
    """Run the deterministic V1 rules inside a worker-owned transaction.

    Kept as the compatibility entry point for the existing rules, but no
    longer called by :func:`emit_domain_event` and no longer mutates delivery
    state. The durable worker owns attempts, retries and terminal status.
    """
    EventEnvelope.from_record(event)
    if event.event_type in {
        "TASK_CREATED", "TASK_UPDATED", "TASK_PROGRESS_CHANGED",
        "TASK_COMPLETED", "AI_ACTION_REVERTED",
    }:
        _validate_task_event(db, event)
    elif event.event_type == "FIELD_SUBMISSION_CREATED":
        _validate_field_claim(db, event)


def _validate_task_event(db: Session, event: DomainEvent) -> None:
    task = db.get(Task, event.entity_id)
    if not task or task.project_id != event.project_id:
        return
    progress = float(task.progress_percentage or 0)
    if not 0 <= progress <= 100:
        _finding(
            db, event, "PROGRESS_OUT_OF_RANGE", "DATA_INCONSISTENCY", "CRITICAL",
            "Task progress is outside the valid range",
            "The persisted progress value is not between 0 and 100.",
            {"progress": progress, "status": task.status.value}, [task.id],
        )
    if progress > 0 and task.status in {TaskStatus.BACKLOG, TaskStatus.TODO}:
        _finding(
            db, event, "PROGRESS_STATUS_CONFLICT", "PROGRESS_CONFLICT", "HIGH",
            "Task progress conflicts with task status",
            "The task has reported progress while its status still indicates work has not started.",
            {"progress": progress, "status": task.status.value}, [task.id],
        )
    if task.planned_start_date and task.planned_end_date and task.planned_end_date < task.planned_start_date:
        _finding(
            db, event, "TASK_DATE_ORDER_INVALID", "SCHEDULE_CONFLICT", "HIGH",
            "Task finish date precedes its start date",
            "Deterministic date validation found an impossible planned date order.",
            {"start": task.planned_start_date.isoformat(), "finish": task.planned_end_date.isoformat()}, [task.id],
        )
    _validate_task_model_context(db, event, task)


def _validate_task_model_context(db: Session, event: DomainEvent, task: Task) -> None:
    version = db.query(IFCModelVersion).filter(
        IFCModelVersion.project_id == task.project_id,
        IFCModelVersion.processing_status.in_(["READY", "READY_WITH_WARNINGS"]),
    ).order_by(IFCModelVersion.is_active.desc(), IFCModelVersion.created_at.desc()).first()
    if not version:
        return
    text = f"{task.name} {task.description or ''}".casefold()
    required = {
        "WINDOW": (["window", "windows", "glazing", "نافذة", "نوافذ"], ["IfcWindow"]),
        "DOOR": (["door", "doors", "باب", "أبواب"], ["IfcDoor"]),
        "WALL": (["wall", "partition", "جدار", "قاطع"], ["IfcWall", "IfcWallStandardCase"]),
    }
    types = {value for (value,) in db.query(IFCElement.entity_type).filter(IFCElement.version_id == version.id).distinct().all()}
    for category, (terms, classes) in required.items():
        if any(term in text for term in terms) and not types.intersection(classes):
            _finding(
                db, event, f"TASK_MODEL_{category}_MISSING", "TASK_MODEL_MISMATCH", "HIGH",
                f"Task scope has no matching {category.lower()} elements in the current IFC",
                "Task terminology and deterministic IFC entity classes are inconsistent.",
                {"taskText": text[:1000], "expectedClasses": classes, "versionId": str(version.id)}, [task.id],
                model_revision_id=version.id,
            )


def _validate_field_claim(db: Session, event: DomainEvent) -> None:
    submission = db.get(FieldSubmission, event.entity_id)
    if not submission or submission.project_id != event.project_id:
        return
    task = db.get(Task, submission.task_id)
    if task is not None and task.project_id != event.project_id:
        return
    description = str(submission.description or "").casefold()
    if task and task.status in {TaskStatus.BACKLOG, TaskStatus.TODO} and any(
        word in description for word in ("finished", "complete", "completed", "انته", "خلص")
    ):
        _finding(
            db, event, "FIELD_CLAIM_BEFORE_TASK_START", "SUSPICIOUS_UPDATE", "HIGH",
            "Field completion claim conflicts with task status",
            "A worker field claim reports completion while the official task is not started. The claim remains unverified.",
            {"taskStatus": task.status.value, "claim": description[:1000]}, [task.id],
        )


def _finding(
    db: Session,
    event: DomainEvent,
    code: str,
    category: str,
    severity: str,
    title: str,
    description: str,
    evidence: dict,
    task_ids: list[UUID],
    model_revision_id: UUID | None = None,
) -> AIInsight:
    fingerprint = hashlib.sha256(
        json.dumps({"project": str(event.project_id), "code": code,
                    "subjects": sorted(str(i) for i in task_ids) or [f"{event.entity_type}:{event.entity_id}"]},
                   sort_keys=True).encode()
    ).hexdigest()
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": int(fingerprint[:15], 16)})
    existing = db.query(AIInsight).filter(AIInsight.fingerprint == fingerprint).first()
    if existing is None:
        existing = db.query(AIInsight).filter(
            AIInsight.project_id == event.project_id, AIInsight.source_engine == "DOMAIN_EVENT_RULES_V1",
            AIInsight.insight_type == code,
            AIInsight.related_task_ids_json == [str(i) for i in task_ids],
        ).order_by(AIInsight.created_at).with_for_update().first()
        if existing is not None:
            existing.fingerprint = fingerprint
    if existing:
        from app.services.insight_contract import ACTIVE_STATUSES
        if existing.status in ACTIVE_STATUSES:
            ids = set((existing.evidence_json or {}).get("eventIds", []))
            ids.add(str(event.id))
            existing.evidence_json = {**evidence, "eventId": str(event.id),
                                     "eventType": event.event_type, "eventIds": sorted(ids)}
            existing.severity = severity
        return existing
    item = AIInsight(
        project_id=event.project_id,
        model_revision_id=model_revision_id,
        fingerprint=fingerprint,
        insight_type=code,
        category=category,
        severity=severity,
        confidence=1.0,
        title=title,
        description=description,
        reason="A deterministic event validation rule produced this finding.",
        recommended_action="Review the evidence and correct the project or model state; no automatic mutation was applied.",
        evidence_json={**evidence, "eventId": str(event.id), "eventType": event.event_type,
                       "eventIds": [str(event.id)]},
        affected_json={"tasks": [str(value) for value in task_ids]},
        related_task_ids_json=[str(value) for value in task_ids],
        source_engine="DOMAIN_EVENT_RULES_V1",
        status="OPEN",
    )
    db.add(item)
    project = db.get(Project, event.project_id)
    if severity in {"HIGH", "CRITICAL"} and project and project.project_manager_id:
        db.add(Notification(
            user_id=project.project_manager_id,
            title=f"AI finding: {title}",
            message=description,
            type=NotificationType.SYSTEM,
            project_id=event.project_id,
            related_entity_type="AI_INSIGHT",
            related_entity_id=item.id,
        ))
    return item
