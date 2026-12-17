from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from app.schemas.voice_analysis import (
    ConstructionVoiceResult,
    SuggestedActionType,
    VoiceIntent,
    VoiceQueryTopic,
    VoiceRequestKind,
)
from app.services.voice_task_matcher import normalize


class VoiceRoute(str, Enum):
    ANSWER = "ANSWER"
    ACTION = "ACTION"
    COMMUNICATION = "COMMUNICATION"
    CLARIFICATION = "CLARIFICATION"


_INFORMATION_INTENTS: frozenset[VoiceIntent] = frozenset({
    VoiceIntent.REQUEST_TASK_INFORMATION,
    VoiceIntent.REQUEST_INFORMATION,
})

_COMMUNICATION_INTENTS: frozenset[VoiceIntent] = frozenset({
    VoiceIntent.SEND_MESSAGE,
    VoiceIntent.SEND_PROJECT_UPDATE,
    VoiceIntent.SEND_OWNER_UPDATE,
    VoiceIntent.SEND_ENGINEER_UPDATE,
    VoiceIntent.SEND_CONSULTANT_UPDATE,
})

_COMMUNICATION_ACTIONS: frozenset[SuggestedActionType] = frozenset({
    SuggestedActionType.SEND_OWNER_UPDATE,
    SuggestedActionType.SEND_PROJECT_MESSAGE,
})

_INTENT_TOPIC_FALLBACK: dict[VoiceIntent, VoiceQueryTopic] = {
    VoiceIntent.REQUEST_TASK_INFORMATION: VoiceQueryTopic.TASK_STATUS,
    VoiceIntent.REQUEST_INFORMATION: VoiceQueryTopic.PROJECT_PROGRESS,
}

_HEDGE_MARKERS: tuple[str, ...] = (
    "اتوقع", "بتوقع", "اعتقد", "بعتقد", "بظن", "اظن", "بشك",
    "يمكن", "ممكن يكون", "مش متاكد", "على ما اعتقد",
    "حاسس انه", "بحس انه", "شكله انه", "شكلها انه",
    "i think", "i believe", "i expect", "i suspect", "i guess", "not sure",
    "maybe", "probably", "seems like", "it looks like", "i feel like",
)

_HEDGE_PATTERN = re.compile(
    "(?:^|\\s|و|ف)(?:" + "|".join(re.escape(marker) for marker in _HEDGE_MARKERS)
    + ")(?:\\s|$)"
)

_PROBLEM_INTENTS: frozenset[VoiceIntent] = frozenset({
    VoiceIntent.REPORT_TASK_BLOCKER,
    VoiceIntent.REPORT_TASK_DELAY,
    VoiceIntent.CREATE_ISSUE,
    VoiceIntent.REPORT_DEFECT,
    VoiceIntent.REPORT_QUALITY_ISSUE,
    VoiceIntent.REPORT_SAFETY_ISSUE,
    VoiceIntent.REPORT_MATERIAL_SHORTAGE,
    VoiceIntent.REPORT_EQUIPMENT_PROBLEM,
})


def _is_hedged(result: ConstructionVoiceResult) -> bool:
    spoken = normalize(" ".join(
        part
        for part in (result.original_transcript, result.normalized_transcript)
        if part
    ))
    return bool(spoken) and _HEDGE_PATTERN.search(f" {spoken} ") is not None


def _uncertainty_topic(result: ConstructionVoiceResult) -> VoiceQueryTopic:
    if result.query.topic != VoiceQueryTopic.UNKNOWN:
        return result.query.topic
    if result.problems or (set(result.detected_intents) & _PROBLEM_INTENTS):
        return VoiceQueryTopic.OPEN_ISSUES
    return VoiceQueryTopic.PROJECT_PROGRESS


@dataclass(frozen=True)
class RouteDecision:
    route: VoiceRoute
    topic: VoiceQueryTopic = VoiceQueryTopic.UNKNOWN
    reason: str = ""

    @property
    def is_answer(self) -> bool:
        return self.route == VoiceRoute.ANSWER


def route_request(result: ConstructionVoiceResult) -> RouteDecision:
    intents = set(result.detected_intents)
    actions = [action.type for action in result.suggested_actions]

    if any(action in _COMMUNICATION_ACTIONS for action in actions):
        return RouteDecision(
            VoiceRoute.COMMUNICATION,
            reason="messaging handler proposed",
        )

    if actions:
        return RouteDecision(VoiceRoute.ACTION, reason="executable action proposed")


    if intents & _COMMUNICATION_INTENTS:
        return RouteDecision(
            VoiceRoute.COMMUNICATION,
            reason="communication intent without a complete handler",
        )

    asked = (
        result.request_kind
        in {VoiceRequestKind.QUESTION, VoiceRequestKind.REASONING}
        or bool(intents & _INFORMATION_INTENTS)
    )
    if asked:
        topic = result.query.topic
        if topic == VoiceQueryTopic.UNKNOWN:
            if result.request_kind == VoiceRequestKind.REASONING:
                topic = VoiceQueryTopic.PRIORITY_FOCUS
            else:
                for intent in intents:
                    if intent in _INTENT_TOPIC_FALLBACK:
                        topic = _INTENT_TOPIC_FALLBACK[intent]
                        break
        return RouteDecision(
            VoiceRoute.ANSWER,
            topic=topic,
            reason=(
                "question with an explicit topic"
                if result.query.topic != VoiceQueryTopic.UNKNOWN
                else "question with a topic inferred from intent"
            ),
        )

    if result.request_kind == VoiceRequestKind.STATEMENT and _is_hedged(result):
        return RouteDecision(
            VoiceRoute.ANSWER,
            topic=_uncertainty_topic(result),
            reason="uncertain statement answered from the record",
        )

    if result.progress.mentioned and result.progress.percentage is not None:
        return RouteDecision(
            VoiceRoute.ACTION,
            reason="progress stated without a resolved target",
        )

    return RouteDecision(
        VoiceRoute.CLARIFICATION,
        reason="no action, no question, and no progress figure",
    )


def needs_progress_draft(result: ConstructionVoiceResult) -> bool:
    return (
        not result.suggested_actions
        and result.progress.mentioned
        and result.progress.percentage is not None
    )
