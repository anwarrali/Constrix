from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.agent_run import AgentRun as AgentRunRecord
from app.models.user import User
from app.services.agents.registry import AGENTS, BY_NAME
from app.services.authorization import has_permission

EVENT_COOLDOWN = timedelta(minutes=10)


class TriggerType:
    MANUAL = "MANUAL"
    EVENT = "EVENT"


@dataclass(frozen=True)
class RunDecision:
    agent: str
    should_run: bool
    reason: str
    skip_code: str | None = None

    def as_json(self) -> dict:
        return {
            "agent": self.agent, "shouldRun": self.should_run,
            "reason": self.reason, "skipCode": self.skip_code,
        }


def agents_for_event(event_type: str) -> list[str]:
    return [agent.name for agent in AGENTS if event_type in agent.subscribes_to]


def event_subscription_map() -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for agent in AGENTS:
        for event in agent.subscribes_to:
            mapping.setdefault(event, []).append(agent.name)
    return mapping


def decide(
    db: Session,
    *,
    user: User,
    project_id,
    agent_name: str,
    trigger_type: str = TriggerType.MANUAL,
    event_type: str | None = None,
    now: datetime | None = None,
) -> RunDecision:
    agent = BY_NAME.get(agent_name)
    if agent is None:
        return RunDecision(agent_name, False, f"No agent named {agent_name!r}", "UNKNOWN_AGENT")

    if not has_permission(db, user, agent.permission_code, project_id):
        return RunDecision(
            agent_name, False,
            f"The caller does not hold {agent.permission_code}.", "FORBIDDEN",
        )

    if trigger_type == TriggerType.EVENT:
        if event_type and event_type not in agent.subscribes_to:
            return RunDecision(
                agent_name, False,
                f"{agent_name} does not subscribe to {event_type}.", "NOT_SUBSCRIBED",
            )
        if db.info.get("agent_event_replay"):
            return RunDecision(agent_name, True, "Durable event processing after cooldown or replay")
        moment = now or datetime.now(timezone.utc)
        recent = (
            db.query(AgentRunRecord)
            .filter(
                AgentRunRecord.project_id == project_id,
                AgentRunRecord.agent_name == agent_name,
                AgentRunRecord.status == "SUCCEEDED",
                AgentRunRecord.created_at >= moment - EVENT_COOLDOWN,
            )
            .first()
        )
        if recent:
            return RunDecision(
                agent_name, False,
                (
                    f"{agent_name} already ran on this project within "
                    f"{int(EVENT_COOLDOWN.total_seconds() // 60)} minutes; "
                    "a burst of events is one action, not many."
                ),
                "COOLDOWN",
            )
        return RunDecision(agent_name, True, f"{event_type} matched {agent_name}'s subscription.")

    return RunDecision(agent_name, True, "Requested directly.")
