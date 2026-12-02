"""Static, versioned handlers for committed domain events."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_governance import DomainEvent
from app.services.domain_event_contracts import EventEnvelope


class HandlerError(RuntimeError):
    """Base class whose message is never persisted or logged."""


class TransientHandlerError(HandlerError):
    """The same handler version may succeed on a later attempt."""


class PermanentHandlerError(HandlerError):
    """Retrying this handler version cannot make the input valid."""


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
    # Deferred import prevents the dispatcher (which owns the event vocabulary)
    # and the handler registry from importing each other at module load time.
    from app.services.domain_event_dispatcher import process_event

    process_event(db, event)


def _automatic_agents(
    db: Session, event: DomainEvent, _envelope: EventEnvelope,
) -> None:
    # Call the non-swallowing entry point. The durable worker, not an inline
    # API transaction, now decides whether a failure is retried.
    from app.services.agents.event_subscriber import handle_event

    # Durable delivery: an agent in cooldown must defer this event (RetryLater)
    # rather than skip it, or a second report filed within the cooldown window
    # would be acknowledged without ever being analysed.
    db.info["agent_event_transaction"] = True
    result = handle_event(db, event)
    if result.get("agentsFailed"):
        raise TransientHandlerError("One or more bounded agents failed")


DETERMINISTIC_EVENT_TYPES = frozenset({
    "TASK_CREATED", "TASK_UPDATED", "TASK_PROGRESS_CHANGED", "TASK_COMPLETED",
    "FIELD_SUBMISSION_CREATED", "AI_ACTION_REVERTED",
})

#: Every event some agent subscribes to (see `agents/registry.py`). Site
#: reports were missing here, so filing a report — the main field signal —
#: never reached the Site Report Agent or the Project Intelligence Agent.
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
