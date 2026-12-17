from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


class Certainty(str, Enum):
    FACT = "FACT"
    DETECTED = "DETECTED"
    INFERRED = "INFERRED"
    RECOMMENDATION = "RECOMMENDATION"
    UNCERTAIN = "UNCERTAIN"


MAX_CONFIDENCE = {
    Certainty.FACT: 1.0,
    Certainty.DETECTED: 0.9,
    Certainty.INFERRED: 0.7,
    Certainty.RECOMMENDATION: 0.7,
    Certainty.UNCERTAIN: 0.3,
}


def json_safe(value):
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


@dataclass(frozen=True)
class Evidence:
    source_type: str
    source_id: str
    label: str
    detail: dict = field(default_factory=dict)

    def as_json(self) -> dict:
        return {
            "sourceType": self.source_type, "sourceId": self.source_id,
            "label": self.label, "detail": json_safe(self.detail),
        }


@dataclass(frozen=True)
class AgentFinding:
    code: str
    certainty: Certainty
    severity: str
    confidence: float
    title: str
    description: str
    reason: str
    recommended_action: str
    evidence: list[Evidence] = field(default_factory=list)
    affected: dict = field(default_factory=dict)
    related_task_ids: list[str] = field(default_factory=list)
    related_issue_ids: list[str] = field(default_factory=list)
    potential_impact: str | None = None
    identity_key: str | None = None
    message_params: dict | None = None

    def __post_init__(self):
        ceiling = MAX_CONFIDENCE[self.certainty]
        if self.confidence > ceiling:
            raise ValueError(
                f"{self.code}: confidence {self.confidence} exceeds the {ceiling} "
                f"ceiling for a {self.certainty.value} claim"
            )
        if self.certainty is not Certainty.UNCERTAIN and not self.evidence:
            raise ValueError(f"{self.code}: a {self.certainty.value} claim needs evidence")

    @property
    def requires_confirmation(self) -> bool:
        return self.certainty is Certainty.RECOMMENDATION

    def as_evidence_json(self) -> dict:
        return {
            "certainty": self.certainty.value,
            "claims": [item.as_json() for item in self.evidence],
            "requiresConfirmation": self.requires_confirmation,
        }


@dataclass(frozen=True)
class AgentSpec:
    name: str
    title: str
    responsibility: str
    allowed_tools: tuple[str, ...]
    permission_code: str
    source_engine: str
    subscribes_to: tuple[str, ...] = ()
    analyzer: object = field(repr=False, default=None)

    def as_definition(self) -> dict:
        return {
            "name": self.name, "title": self.title,
            "responsibility": self.responsibility,
            "allowedTools": list(self.allowed_tools),
            "permission": self.permission_code,
            "sourceEngine": self.source_engine,
            "subscribesTo": list(self.subscribes_to),
        }


class AgentError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
