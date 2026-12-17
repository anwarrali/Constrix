from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_governance import DomainEvent
from app.services.domain_event_contracts import EventEnvelope


class HandlerError(RuntimeError):
    pass


class TransientHandlerError(HandlerError):
    pass


class PermanentHandlerError(HandlerError):
    pass


HandlerFunction = Callable[[Session, DomainEvent, EventEnvelope], None]


@dataclass(frozen=True)
class HandlerSpec:
    name: str
    version: int
    event_types: frozenset[str]
    function: HandlerFunction
    enabled: Callable[[], bool] = lambda: True

    def accepts(self, event_type: str) -> bool:
        return event_type in self.event_types and self.enabled()


def _deterministic_rules(
    db: Session, event: DomainEvent, _envelope: EventEnvelope,
) -> None:
    from app.services.domain_event_dispatcher import process_event

    process_event(db, event)


def _automatic_agents(
    db: Session, event: DomainEvent, _envelope: EventEnvelope,
) -> None:
    from app.services.agents.event_subscriber import handle_event

    db.info["agent_event_transaction"] = True
    result = handle_event(db, event)
    if result.get("agentsFailed"):
        raise TransientHandlerError("One or more bounded agents failed")


DETERMINISTIC_EVENT_TYPES = frozenset({
    "TASK_CREATED", "TASK_UPDATED", "TASK_PROGRESS_CHANGED", "TASK_COMPLETED",
    "FIELD_SUBMISSION_CREATED", "AI_ACTION_REVERTED",
})

AGENT_EVENT_TYPES = frozenset({
    "SITE_REPORT_CREATED", "SITE_REPORT_REVIEWED",
    "FIELD_SUBMISSION_CREATED", "FIELD_SUBMISSION_VERIFIED", "DOCUMENT_UPLOADED",
    "IFC_UPLOADED", "IFC_REVISION_CREATED", "DESIGN_CHANGE_CREATED",
    "CONSULTANT_REVIEW_COMPLETED", "TASK_UPDATED", "TASK_PROGRESS_CHANGED",
    "TASK_COMPLETED",
})


HANDLERS: tuple[HandlerSpec, ...] = (
    HandlerSpec(
        name="deterministic_domain_rules",
        version=1,
        event_types=DETERMINISTIC_EVENT_TYPES,
        function=_deterministic_rules,
    ),
    HandlerSpec(
        name="automatic_project_agents",
        version=1,
        event_types=AGENT_EVENT_TYPES,
        function=_automatic_agents,
        enabled=lambda: settings.AGENT_AUTO_ANALYSIS_ENABLED,
    ),
)


def handlers_for_event(
    event_type: str, handlers: tuple[HandlerSpec, ...] = HANDLERS,
) -> tuple[HandlerSpec, ...]:
    return tuple(handler for handler in handlers if handler.accepts(event_type))


def handler_by_identity(
    name: str, version: int, handlers: tuple[HandlerSpec, ...] = HANDLERS,
) -> HandlerSpec | None:
    return next(
        (handler for handler in handlers if handler.name == name and handler.version == version),
        None,
    )
