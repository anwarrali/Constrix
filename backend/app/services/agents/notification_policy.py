from __future__ import annotations

from dataclasses import dataclass

from app.services.notification_service import (
    CATEGORY_SYSTEM,
    CATEGORY_WORKFLOW,
    PRIORITY_IMPORTANT,
    PRIORITY_INFO,
    PRIORITY_NORMAL,
)

URGENT_CONFIDENCE = 0.85
REVIEW_CONFIDENCE = 0.6

URGENT_SEVERITIES = frozenset({"HIGH", "CRITICAL"})


@dataclass(frozen=True)
class NotificationDecision:
    notify: bool
    priority: str = PRIORITY_NORMAL
    category: str = CATEGORY_SYSTEM
    requires_action: bool = False
    band: str = "INFORMATIONAL"
    reason: str = ""

    def as_json(self) -> dict:
        return {
            "notify": self.notify, "priority": self.priority,
            "band": self.band, "requiresAction": self.requires_action,
            "reason": self.reason,
        }


def decide_notification(*, certainty: str, confidence: float, severity: str) -> NotificationDecision:
    from app.services.insight_contract import severity as normalized_severity
    severity = normalized_severity(severity)
    if certainty == "UNCERTAIN":
        return NotificationDecision(
            notify=False, band="INFORMATIONAL",
            reason=(
                "The agent could not reach a conclusion. Recorded for review; "
                "an inability to assess is not an alert."
            ),
        )

    if certainty == "RECOMMENDATION":
        return NotificationDecision(
            notify=True, priority=PRIORITY_NORMAL, category=CATEGORY_WORKFLOW,
            requires_action=True, band="REVIEW_RECOMMENDED",
            reason="A recommended action needs a decision from a person.",
        )

    if confidence >= URGENT_CONFIDENCE and severity in URGENT_SEVERITIES:
        return NotificationDecision(
            notify=True, priority=PRIORITY_IMPORTANT, category=CATEGORY_WORKFLOW,
            requires_action=True, band="URGENT",
            reason=(
                f"Confidence {confidence:.2f} and {severity} severity: reliable enough "
                "to act on and serious enough to need attention now."
            ),
        )

    if confidence >= REVIEW_CONFIDENCE:
        return NotificationDecision(
            notify=True, priority=PRIORITY_NORMAL, category=CATEGORY_SYSTEM,
            requires_action=False, band="REVIEW_RECOMMENDED",
            reason=f"Confidence {confidence:.2f}: worth a look, not worth an interruption.",
        )

    return NotificationDecision(
        notify=False, band="INFORMATIONAL",
        reason=(
            f"Confidence {confidence:.2f} is below the {REVIEW_CONFIDENCE} threshold. "
            "Recorded for review rather than pushed."
        ),
    )


def compose_message(*, finding_title: str, description: str, severity: str,
                    confidence: float, recommended_action: str, agent_title: str,
                    location: str | None, evidence_count: int) -> str:
    lines = [description.strip()]
    if location:
        lines.append(f"Where: {location}")
    lines.append(f"Severity {severity} · confidence {int(round(confidence * 100))}%")
    lines.append(
        f"Based on {evidence_count} source record(s)." if evidence_count
        else "No supporting records were available."
    )
    lines.append(f"Detected by: {agent_title}")
    if recommended_action:
        lines.append(f"Suggested next step: {recommended_action}")
    return "\n".join(lines)
