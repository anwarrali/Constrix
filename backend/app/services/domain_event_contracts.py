"""Versioned contracts for Constrix's project-scoped domain-event envelope.

The database row is the outbox. This module is the boundary that keeps that
row small, JSON-safe and free of document text, prompts, comments and other
engineering evidence. Handlers read authoritative current state by identifier.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


CURRENT_EVENT_SCHEMA_VERSION = 1
PROJECT_INTERNAL = "PROJECT_INTERNAL"
MAX_PAYLOAD_BYTES = 16_384
MAX_STRING_LENGTH = 500
MAX_LIST_LENGTH = 100


class EventEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    type: str = Field(min_length=1, max_length=50)
    id: UUID
    version: str | None = Field(default=None, max_length=160)


class EventEnvelope(BaseModel):
    """The immutable handler input reconstructed from one committed row."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    event_id: UUID = Field(alias="eventId")
    schema_version: Literal[1] = Field(alias="schemaVersion")
    event_type: str = Field(alias="eventType", min_length=1, max_length=80)
    project_id: UUID = Field(alias="projectId")
    entity: EventEntity
    occurred_at: datetime = Field(alias="occurredAt")
    recorded_at: datetime = Field(alias="recordedAt")
    actor_user_id: UUID | None = Field(default=None, alias="actorUserId")
    correlation_id: str = Field(alias="correlationId", min_length=1, max_length=160)
    causation_id: UUID | None = Field(default=None, alias="causationId")
    idempotency_key: str = Field(alias="idempotencyKey", min_length=1, max_length=180)
    changed_fields: list[str] = Field(default_factory=list, alias="changedFields", max_length=100)
    payload: dict
    sensitivity: Literal["PROJECT_INTERNAL"] = PROJECT_INTERNAL

    @field_validator("changed_fields")
    @classmethod
    def validate_changed_fields(cls, values: list[str]) -> list[str]:
        if any(not isinstance(value, str) or not value or len(value) > 80 for value in values):
            raise ValueError("changedFields entries must be non-empty strings of at most 80 characters")
        if len(values) != len(set(values)):
            raise ValueError("changedFields must not contain duplicates")
        return values

    @classmethod
    def from_record(cls, event) -> "EventEnvelope":
        recorded_at = event.created_at
        if recorded_at is None:
            raise ValueError("A domain event must be flushed before its envelope is read")
        payload = validate_event_payload(event.event_type, event.payload_json or {})
        return cls.model_validate({
            "eventId": event.id,
            "schemaVersion": event.schema_version,
            "eventType": event.event_type,
            "projectId": event.project_id,
            "entity": {
                "type": event.entity_type,
                "id": event.entity_id,
                "version": event.entity_version,
            },
            "occurredAt": recorded_at,
            "recordedAt": recorded_at,
            "actorUserId": event.actor_user_id,
            "correlationId": event.correlation_id,
            "causationId": event.causation_id,
            "idempotencyKey": event.idempotency_key,
            "changedFields": event.changed_fields_json or [],
            "payload": payload,
            "sensitivity": event.sensitivity,
        })


# Every event has an explicit entity kind and payload allow-list. Optional
# values let producers add only the metadata they know without inventing data.
EVENT_ENTITY_TYPES: dict[str, frozenset[str]] = {
    "TASK_CREATED": frozenset({"TASK"}),
    "TASK_UPDATED": frozenset({"TASK"}),
    "TASK_PROGRESS_CHANGED": frozenset({"TASK"}),
    "TASK_COMPLETED": frozenset({"TASK"}),
    "ISSUE_CREATED": frozenset({"ISSUE"}),
    "DESIGN_CHANGE_CREATED": frozenset({"DESIGN_CHANGE"}),
    "FIELD_SUBMISSION_CREATED": frozenset({"FIELD_SUBMISSION"}),
    "FIELD_SUBMISSION_VERIFIED": frozenset({"FIELD_SUBMISSION"}),
    "CONSULTANT_REVIEW_COMPLETED": frozenset({"TASK_REVIEW"}),
    "IFC_UPLOADED": frozenset({"IFC_MODEL_VERSION"}),
    "IFC_REVISION_CREATED": frozenset({"IFC_MODEL_VERSION"}),
    "DOCUMENT_UPLOADED": frozenset({"DOCUMENT"}),
    "PROJECT_STRUCTURE_CHANGED": frozenset({"PROJECT"}),
    "AI_ACTION_REVERTED": frozenset({"TASK"}),
    "SITE_REPORT_CREATED": frozenset({"SITE_REPORT"}),
    "SITE_REPORT_REVIEWED": frozenset({"SITE_REPORT"}),
}


STRING = "string"
UUID_STRING = "uuid"
BOOLEAN = "boolean"
INTEGER = "integer"
NUMBER = "number"
STRING_LIST = "string_list"

EVENT_PAYLOAD_FIELDS: dict[str, dict[str, str]] = {
    "TASK_CREATED": {"taskCode": STRING, "status": STRING},
    "TASK_UPDATED": {
        "taskCode": STRING, "status": STRING,
        "assignmentsChanged": BOOLEAN, "dependenciesChanged": BOOLEAN,
    },
    "TASK_PROGRESS_CHANGED": {
        "previousProgress": NUMBER, "progress": NUMBER,
        "previousStatus": STRING, "status": STRING, "source": STRING,
    },
    "TASK_COMPLETED": {
        "taskCode": STRING, "route": STRING, "reviewId": UUID_STRING,
        "actualEndDate": STRING,
    },
    "ISSUE_CREATED": {"severity": STRING, "category": STRING},
    "DESIGN_CHANGE_CREATED": {"disciplines": STRING_LIST},
    "FIELD_SUBMISSION_CREATED": {"taskId": UUID_STRING, "status": STRING},
    "FIELD_SUBMISSION_VERIFIED": {"taskId": UUID_STRING, "status": STRING},
    "CONSULTANT_REVIEW_COMPLETED": {
        "taskId": UUID_STRING, "decision": STRING, "submissionNumber": INTEGER,
    },
    "IFC_UPLOADED": {"compatibilityFindingCodes": STRING_LIST, "elementCount": INTEGER},
    "IFC_REVISION_CREATED": {
        "compatibilityFindingCodes": STRING_LIST, "elementCount": INTEGER,
        "parentVersionId": UUID_STRING,
    },
    "DOCUMENT_UPLOADED": {
        "documentType": STRING, "detectedFormat": STRING, "taskId": UUID_STRING,
    },
    "PROJECT_STRUCTURE_CHANGED": {"changedSections": STRING_LIST},
    "AI_ACTION_REVERTED": {"revertedActionId": UUID_STRING, "revertActionId": UUID_STRING},
    "SITE_REPORT_CREATED": {},
    "SITE_REPORT_REVIEWED": {},
}


def validate_event_identity(event_type: str, entity_type: str) -> None:
    allowed = EVENT_ENTITY_TYPES.get(event_type)
    if allowed is None:
        raise ValueError(f"Unsupported domain event: {event_type}")
    if entity_type not in allowed:
        raise ValueError(
            f"{event_type} requires entity type {sorted(allowed)}, not {entity_type!r}"
        )


def validate_event_payload(event_type: str, payload: dict | None) -> dict:
    """Validate and copy an event payload without coercing unsafe values."""
    if event_type not in EVENT_PAYLOAD_FIELDS:
        raise ValueError(f"Unsupported domain event: {event_type}")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError("Domain event payload must be an object")
    allowed = EVENT_PAYLOAD_FIELDS[event_type]
    unknown = sorted(set(payload) - set(allowed))
    if unknown:
        raise ValueError(f"Unsupported payload fields for {event_type}: {unknown}")

    validated: dict = {}
    for name, value in payload.items():
        if value is None:
            validated[name] = None
            continue
        _validate_payload_value(name, value, allowed[name])
        validated[name] = value

    encoded = json.dumps(validated, separators=(",", ":"), ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise ValueError(f"Domain event payload exceeds {MAX_PAYLOAD_BYTES} bytes")
    return validated


def _validate_payload_value(name: str, value, kind: str) -> None:
    if kind == STRING:
        if not isinstance(value, str) or len(value) > MAX_STRING_LENGTH:
            raise ValueError(f"{name} must be a string of at most {MAX_STRING_LENGTH} characters")
        return
    if kind == UUID_STRING:
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a UUID string")
        try:
            UUID(value)
        except ValueError as exc:
            raise ValueError(f"{name} must be a UUID string") from exc
        return
    if kind == BOOLEAN:
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be a boolean")
        return
    if kind == INTEGER:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer")
        return
    if kind == NUMBER:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a number")
        return
    if kind == STRING_LIST:
        if not isinstance(value, list) or len(value) > MAX_LIST_LENGTH:
            raise ValueError(f"{name} must be a list with at most {MAX_LIST_LENGTH} entries")
        if any(not isinstance(item, str) or len(item) > MAX_STRING_LENGTH for item in value):
            raise ValueError(f"{name} entries must be bounded strings")
        return
    raise ValueError(f"No validator configured for payload field {name}")
