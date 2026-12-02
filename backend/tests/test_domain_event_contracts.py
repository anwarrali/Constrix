"""Versioned event-envelope and payload allow-list contracts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.domain_event_contracts import (
    CURRENT_EVENT_SCHEMA_VERSION,
    EventEnvelope,
    validate_event_identity,
    validate_event_payload,
)


FIXTURE = (
    Path(__file__).parent / "fixtures" / "domain_events" / "ifc_task_revision_v1.json"
)


def test_ifc_task_fixture_has_declared_provenance_and_valid_v1_envelope():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["provenance"] == {
        "kind": "SYNTHETIC",
        "purpose": "Reproducible Phase 0 IFC-to-task event contract fixture",
        "containsProductionData": False,
    }
    envelope = EventEnvelope.model_validate(data["event"])
    assert envelope.schema_version == CURRENT_EVENT_SCHEMA_VERSION
    assert envelope.event_type == "IFC_REVISION_CREATED"
    assert str(envelope.payload["parentVersionId"]) == (
        "30000000-0000-0000-0000-000000000001"
    )
    assert data["taskContext"]["linkedTaskId"] != data["taskContext"]["unrelatedTaskId"]


@pytest.mark.parametrize("event_type,entity_type", [
    ("TASK_UPDATED", "DOCUMENT"),
    ("DOCUMENT_UPLOADED", "TASK"),
    ("IFC_REVISION_CREATED", "TASK"),
])
def test_event_identity_rejects_wrong_entity_kind(event_type, entity_type):
    with pytest.raises(ValueError, match="requires entity type"):
        validate_event_identity(event_type, entity_type)


def test_payload_rejects_unknown_or_sensitive_text_fields():
    with pytest.raises(ValueError, match="Unsupported payload fields"):
        validate_event_payload("DOCUMENT_UPLOADED", {
            "documentType": "DRAWING",
            "documentContents": "sensitive engineering text",
        })
    with pytest.raises(ValueError, match="Unsupported payload fields"):
        validate_event_payload("FIELD_SUBMISSION_CREATED", {
            "taskId": "50000000-0000-0000-0000-000000000001",
            "description": "field evidence text",
        })


def test_payload_rejects_invalid_uuid_and_types_without_coercion():
    with pytest.raises(ValueError, match="UUID"):
        validate_event_payload("FIELD_SUBMISSION_CREATED", {"taskId": "not-a-uuid"})
    with pytest.raises(ValueError, match="boolean"):
        validate_event_payload("TASK_UPDATED", {"assignmentsChanged": 1})
    with pytest.raises(ValueError, match="integer"):
        validate_event_payload("IFC_UPLOADED", {"elementCount": True})


def test_payload_accepts_only_declared_bounded_metadata():
    payload = validate_event_payload("TASK_PROGRESS_CHANGED", {
        "previousProgress": 25.0,
        "progress": 50.0,
        "previousStatus": "IN_PROGRESS",
        "status": "IN_PROGRESS",
        "source": "manual",
    })
    assert payload["progress"] == 50.0
    assert "note" not in payload


@pytest.mark.parametrize("event_type", ["SITE_REPORT_CREATED", "SITE_REPORT_REVIEWED"])
def test_site_report_events_have_registered_empty_contracts(event_type):
    validate_event_identity(event_type, "SITE_REPORT")
    assert validate_event_payload(event_type, {}) == {}


def test_durable_worker_and_automatic_agents_are_disabled_by_default():
    assert Settings.model_fields["DOMAIN_EVENT_WORKER_ENABLED"].default is False
    assert Settings.model_fields["AGENT_AUTO_ANALYSIS_ENABLED"].default is False


def test_worker_configuration_rejects_an_unbounded_batch():
    with pytest.raises(ValueError, match="DOMAIN_EVENT_WORKER_BATCH_SIZE"):
        Settings(DOMAIN_EVENT_WORKER_BATCH_SIZE=0)
