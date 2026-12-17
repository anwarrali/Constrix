from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from app.schemas.voice_analysis import VoiceQueryTopic


class KnowledgeSource(str, Enum):
    PROJECT_STRUCTURED = "PROJECT_STRUCTURED"
    SITE_REPORTS = "SITE_REPORTS"
    IFC_MODEL = "IFC_MODEL"
    DOCUMENTS = "DOCUMENTS"


def _normalise(value: str | None) -> str:
    return " ".join(re.findall(r"[\w]+", str(value or "").casefold(), flags=re.UNICODE))


_ARABIC = re.compile(r"[؀-ۿ]")


def _phrase(text: str, phrase: str) -> bool:
    normalised = _normalise(phrase)
    if not normalised:
        return False
    prefix = "(?:ال)?" if _ARABIC.search(normalised) else ""
    return bool(re.search(rf"(?<!\w){prefix}{re.escape(normalised)}(?!\w)", text))


ROUTES: list[tuple[KnowledgeSource, VoiceQueryTopic | None, tuple[str, ...]]] = [
    (KnowledgeSource.IFC_MODEL, None, (
        "clash", "clashes", "conflict with", "conflicts with", "interference",
        "intersect", "intersects",
        "pass through", "passes through", "run through", "runs through",
        "ifc", "bim model", "model element", "coordination finding",
        "تعارض", "تصادم", "تداخل", "يمر خلال", "عنصر في النموذج", "النموذج ثلاثي الأبعاد",
    )),
    (KnowledgeSource.SITE_REPORTS, VoiceQueryTopic.LATEST_SITE_REPORT, (
        "latest site report", "last site report", "site report", "daily report",
        "آخر تقرير موقع", "تقرير الموقع", "التقرير اليومي", "آخر تقرير",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.PROJECT_PROGRESS, (
        "project progress", "overall progress", "how far along", "percent complete",
        "percentage complete", "completion percentage",
        "تقدم المشروع", "نسبة الإنجاز", "نسبة الانجاز", "وين وصلنا",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.OPEN_ISSUES, (
        "open issues", "outstanding issues", "current issues", "any issues",
        "المشاكل المفتوحة", "المشاكل الحالية", "المشاكل",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.BLOCKED_TASKS, (
        "blocked tasks", "what is blocked", "which tasks are blocked",
        "المهام المتوقفة", "المهام المعلقة",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.REMAINING_TASKS, (
        "remaining tasks", "tasks left", "what is left", "outstanding tasks",
        "المهام المتبقية", "شو باقي",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.IN_PROGRESS_TASKS, (
        "in progress tasks", "tasks in progress", "ongoing tasks",
        "المهام الجارية", "المهام قيد التنفيذ",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.COMPLETED_TASKS, (
        "completed tasks", "finished tasks", "done tasks",
        "المهام المنجزة", "المهام المكتملة",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.NOT_STARTED_TASKS, (
        "not started", "tasks not started", "unstarted tasks",
        "المهام غير المبدوءة", "لم تبدأ",
    )),
    (KnowledgeSource.PROJECT_STRUCTURED, VoiceQueryTopic.NEXT_TASK, (
        "next task", "what should i do next", "what is next",
        "المهمة التالية", "شو بعدين",
    )),
    (KnowledgeSource.DOCUMENTS, None, (
        "specification", "spec says", "the contract says", "clause", "according to the contract",
        "bill of quantities", "boq", "drawing says", "method statement", "datasheet",
        "المواصفات", "العقد", "بند", "جدول الكميات", "كراسة الشروط",
    )),
]

DOCUMENT_INTENT = (
    "say about", "says about", "stated in", "written in", "as written",
    "according to", "clause", "section",
    "ماذا تقول", "شو بتقول", "منصوص", "مكتوب في",
)


@dataclass(frozen=True)
class RoutingDecision:
    source: KnowledgeSource
    topic: VoiceQueryTopic | None
    confidence: float
    matched: str | None
    reason: str
    unavailable: list[str] = field(default_factory=list)

    @property
    def needs_document_retrieval(self) -> bool:
        return self.source is KnowledgeSource.DOCUMENTS

    def as_json(self) -> dict:
        return {
            "source": self.source.value,
            "topic": self.topic.value if self.topic else None,
            "confidence": self.confidence,
            "matched": self.matched,
            "reason": self.reason,
            "unavailable": self.unavailable,
        }


@dataclass(frozen=True)
class SourceAvailability:
    documents: bool = True
    ifc: bool = False
    site_reports: bool = False
    structured: bool = True


DEFAULT_AVAILABILITY = SourceAvailability()

_AVAILABLE_ATTRIBUTE = {
    KnowledgeSource.DOCUMENTS: "documents",
    KnowledgeSource.IFC_MODEL: "ifc",
    KnowledgeSource.SITE_REPORTS: "site_reports",
    KnowledgeSource.PROJECT_STRUCTURED: "structured",
}


def route_question(
    question: str,
    *,
    availability: SourceAvailability = DEFAULT_AVAILABILITY,
) -> RoutingDecision:
    text = _normalise(question)
    if not text:
        return RoutingDecision(
            KnowledgeSource.DOCUMENTS, None, 0.0, None,
            "No question text; nothing to route on.",
        )

    asks_what_a_document_says = any(_phrase(text, hint) for hint in DOCUMENT_INTENT)

    unavailable: list[str] = []
    for source, topic, phrases in ROUTES:
        match = next((phrase for phrase in phrases if _phrase(text, phrase)), None)
        if not match:
            continue
        if source is not KnowledgeSource.DOCUMENTS and asks_what_a_document_says:
            continue
        if not getattr(availability, _AVAILABLE_ATTRIBUTE[source]):
            unavailable.append(source.value)
            continue
        return RoutingDecision(
            source=source, topic=topic, confidence=0.85, matched=match,
            reason=f"The question says {match!r}, which this project answers from {source.value}.",
            unavailable=unavailable,
        )

    return RoutingDecision(
        source=KnowledgeSource.DOCUMENTS, topic=None, confidence=0.3, matched=None,
        reason=(
            "Nothing identified a better source, so the question goes to document "
            "retrieval — the same place every question went before routing existed."
        ),
        unavailable=unavailable,
    )
