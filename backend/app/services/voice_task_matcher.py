from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

RESOLVE_THRESHOLD = 0.62

AMBIGUITY_MARGIN = 0.10

CANDIDATE_THRESHOLD = 0.18

MAX_CANDIDATES = 5


_ARABIC_NOISE = re.compile(r"[ً-ْٰـ]")

_ARABIC_FOLD = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ة": "ه",
    "ى": "ي", "ئ": "ي",
    "ؤ": "و",
    "ٲ": "ا", "ٳ": "ا",
})

_DIGIT_FOLD = str.maketrans({
    **{chr(0x0660 + index): str(index) for index in range(10)},
    **{chr(0x06F0 + index): str(index) for index in range(10)},
})

_WORD = re.compile(r"[\w]+", re.UNICODE)


def normalize(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = _ARABIC_NOISE.sub("", text)
    text = text.translate(_ARABIC_FOLD).translate(_DIGIT_FOLD)
    return " ".join(_WORD.findall(text))


def tokens(value: str | None) -> set[str]:
    normalized = normalize(value)
    return {token for token in normalized.split() if len(token) > 1}


CONSTRUCTION_LEXICON: dict[str, tuple[str, ...]] = {
    "electrical": ("كهرب", "كهربا", "تمديدات كهرب", "electric", "electrical", "wiring", "power"),
    "plumbing": ("صحي", "سباك", "مواسير", "plumb", "sanitary", "pipe", "piping"),
    "hvac": ("تكييف", "تهويه", "دكت", "hvac", "ventilation", "duct", "mechanical"),
    "concrete": ("باطون", "بيتون", "خرسان", "صب", "concrete", "casting", "pour", "pouring"),
    "rebar": ("حديد", "تسليح", "rebar", "reinforcement", "reinforcing", "steel"),
    "formwork": ("طوبار", "شده", "شدات", "formwork", "shuttering", "falsework"),
    "masonry": ("طوب", "بلوك", "block", "blockwork", "masonry", "brick"),
    "plaster": ("قصار", "لياس", "بلاستر", "plaster", "plastering", "render", "rendering"),
    "tiling": ("بلاط", "سيراميك", "قيشاني", "tile", "tiles", "tiling", "ceramic"),
    "painting": ("دهان", "بويا", "paint", "painting", "coating"),
    "waterproofing": ("عزل", "waterproof", "waterproofing", "insulation", "membrane"),
    "excavation": ("حفر", "excavat", "excavation", "digging", "earthwork"),
    "foundation": ("اساسات", "اساس", "قواعد", "foundation", "footing", "footings"),
    "column": ("عمدان", "اعمده", "عمود", "column", "columns"),
    "slab": ("بلاطه", "بلاطات", "slab", "slabs", "deck"),
    "ceiling": ("سقف", "اسقف", "ceiling", "ceilings", "soffit"),
    "wall": ("جدار", "جدران", "حيطان", "wall", "walls", "partition"),
    "opening": ("ابواب", "باب", "شبابيك", "شباك", "door", "doors", "window", "windows"),
    "installation": ("تركيب", "تمديد", "تمديدات", "install", "installation", "fixing", "erection"),
    "inspection": ("فحص", "تفتيش", "معاينه", "inspect", "inspection", "test", "testing", "commissioning"),
    "preparation": ("تحضير", "تجهيز", "prep", "preparation", "preparatory"),
    "fixtures": ("افياش", "مفاتيح", "اناره", "fixture", "fixtures", "fitting", "fittings", "lighting"),
    "finishing": ("تشطيب", "تشطيبات", "finish", "finishing", "finishes"),
    "screed": ("صبه", "مونه", "screed", "levelling", "leveling"),
    "cladding": ("تكسيه", "حجر", "cladding", "facade", "stone"),
    "roofing": ("سطح", "roofing", "roof"),
    "safety": ("سلامه", "امان", "safety", "hse"),
}

_LEVEL_WORDS: dict[str, int] = {
    "ارضي": 0, "الارضي": 0, "ground": 0,
    "اول": 1, "الاول": 1, "اولى": 1, "الاولى": 1, "first": 1, "1st": 1,
    "ثاني": 2, "الثاني": 2, "ثانيه": 2, "second": 2, "2nd": 2,
    "ثالث": 3, "الثالث": 3, "third": 3, "3rd": 3,
    "رابع": 4, "الرابع": 4, "fourth": 4, "4th": 4,
    "خامس": 5, "الخامس": 5, "fifth": 5, "5th": 5,
    "سادس": 6, "السادس": 6, "sixth": 6, "6th": 6,
    "بدروم": -1, "قبو": -1, "basement": -1, "cellar": -1,
}

_LEVEL_HEADS = ("طابق", "طوابق", "دور", "floor", "level", "storey", "story")

_BUILDING_HEADS = ("مبنى", "مبني", "بلوك", "building", "block", "tower", "zone")


def _has_head(word: str, heads: tuple[str, ...]) -> bool:
    return any(head in word for head in heads)


def _levels(normalized: str) -> set[int]:
    found: set[int] = set()
    words = normalized.split()
    for index, word in enumerate(words):
        if not _has_head(word, _LEVEL_HEADS):
            continue
        for neighbour in words[max(0, index - 2):index] + words[index + 1:index + 3]:
            if neighbour in _LEVEL_WORDS:
                found.add(_LEVEL_WORDS[neighbour])
            elif neighbour.isdigit():
                found.add(int(neighbour))
    return found


def _buildings(normalized: str) -> set[str]:
    found: set[str] = set()
    words = normalized.split()
    for index, word in enumerate(words):
        if _has_head(word, _BUILDING_HEADS) and index + 1 < len(words):
            label = words[index + 1]
            if len(label) <= 3 or label.isdigit():
                found.add(label)
    return found


def concepts(value: str | None) -> set[str]:
    normalized = normalize(value)
    if not normalized:
        return set()
    return {
        concept
        for concept, surfaces in CONSTRUCTION_LEXICON.items()
        if any(surface in normalized for surface in surfaces)
    }


@dataclass(frozen=True)
class SpokenReference:
    text: str
    normalized: str
    tokens: set[str]
    concepts: set[str]
    levels: set[int]
    buildings: set[str]

    @classmethod
    def parse(cls, text: str | None) -> "SpokenReference":
        normalized = normalize(text)
        return cls(
            text=text or "",
            normalized=normalized,
            tokens={token for token in normalized.split() if len(token) > 1},
            concepts=concepts(text),
            levels=_levels(normalized),
            buildings=_buildings(normalized),
        )

    def __bool__(self) -> bool:
        return bool(self.normalized)


@dataclass(frozen=True)
class TaskMatch:
    task_id: object
    task_code: str | None
    name: str
    status: str
    progress_percentage: float
    discipline: str | None
    score: float
    reasons: list[str] = field(default_factory=list)

    def as_option(self) -> dict:
        return {
            "value": str(self.task_id),
            "label": f"{self.task_code} — {self.name}" if self.task_code else self.name,
            "status": self.status,
            "progressPercentage": self.progress_percentage,
            "discipline": self.discipline,
            "score": round(self.score, 3),
            "reasons": self.reasons,
        }


@dataclass(frozen=True)
class MatchOutcome:
    resolved_task_id: object | None
    candidates: list[TaskMatch]
    confidence: float

    @property
    def is_resolved(self) -> bool:
        return self.resolved_task_id is not None

    @property
    def is_ambiguous(self) -> bool:
        return self.resolved_task_id is None and bool(self.candidates)


@dataclass(frozen=True)
class _TaskFeatures:
    normalized: str
    tokens: frozenset[str]
    concepts: frozenset[str]
    levels: frozenset[int]
    buildings: frozenset[str]


@lru_cache(maxsize=4096)
def _features(haystack: str) -> _TaskFeatures:
    normalized = normalize(haystack)
    return _TaskFeatures(
        normalized=normalized,
        tokens=frozenset(token for token in normalized.split() if len(token) > 1),
        concepts=frozenset(concepts(haystack)),
        levels=frozenset(_levels(normalized)),
        buildings=frozenset(_buildings(normalized)),
    )


def _fuzzy(left: str, right: str, *, floor: float = 0.0) -> float:
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    matcher = SequenceMatcher(None, left, right)
    if floor and matcher.real_quick_ratio() < floor:
        return 0.0
    if floor and matcher.quick_ratio() < floor:
        return 0.0
    return matcher.ratio()


def score_task(reference: SpokenReference, task, *, refine: bool = True) -> TaskMatch:
    haystack = " ".join(filter(None, [task.name, task.task_code, task.description, task.discipline]))
    features = _features(haystack)
    task_tokens = features.tokens
    task_concepts = features.concepts
    task_levels = features.levels
    task_buildings = features.buildings

    reasons: list[str] = []

    shared_concepts = reference.concepts & task_concepts
    concept_score = (
        len(shared_concepts) / len(reference.concepts) if reference.concepts else 0.0
    )
    if shared_concepts:
        reasons.extend(sorted(shared_concepts))

    shared_tokens = reference.tokens & task_tokens
    token_score = (
        len(shared_tokens) / len(reference.tokens) if reference.tokens else 0.0
    )

    cheap = 0.55 * concept_score + 0.25 * token_score
    fuzzy_score = (
        _fuzzy(
            reference.normalized,
            _features(task.name).normalized,
            floor=(
                max(0.0, (CANDIDATE_THRESHOLD - cheap) / 0.20)
                if cheap < CANDIDATE_THRESHOLD
                else 0.0
            ),
        )
        if refine
        else 0.0
    )

    base = cheap + 0.20 * fuzzy_score

    bonus = 0.0
    penalty = 0.0

    if reference.levels and task_levels:
        if reference.levels & task_levels:
            bonus += 0.14
            reasons.append(f"level:{sorted(reference.levels & task_levels)[0]}")
        else:
            penalty += 0.30
            reasons.append("level-mismatch")

    if reference.buildings and task_buildings:
        if reference.buildings & task_buildings:
            bonus += 0.10
            reasons.append(f"building:{sorted(reference.buildings & task_buildings)[0]}")
        else:
            penalty += 0.22
            reasons.append("building-mismatch")

    if task.discipline and concepts(task.discipline) & reference.concepts:
        bonus += 0.06

    status = str(getattr(task.status, "value", task.status)).upper()
    bonus += {"IN_PROGRESS": 0.04, "REWORK_REQUIRED": 0.02, "TODO": 0.01}.get(status, 0.0)
    if status in {"DONE", "CANCELLED"}:
        penalty += 0.06

    score = base + (1.0 - base) * min(bonus, 1.0)
    score *= 1.0 - min(penalty, 0.9)

    code = normalize(task.task_code)
    if code and code in reference.normalized:
        score = max(score, 0.95)
        reasons.append(f"code:{task.task_code}")

    return TaskMatch(
        task_id=task.id,
        task_code=task.task_code,
        name=task.name,
        status=status,
        progress_percentage=float(task.progress_percentage or 0),
        discipline=task.discipline,
        score=max(0.0, min(1.0, score)),
        reasons=reasons[:4],
    )


REFINE_WIDTH = 25


def _ranked(reference: SpokenReference, tasks: list) -> list[TaskMatch]:
    if len(tasks) <= REFINE_WIDTH:
        return sorted(
            (score_task(reference, task) for task in tasks),
            key=lambda match: match.score,
            reverse=True,
        )
    cheap = sorted(
        (score_task(reference, task, refine=False) for task in tasks),
        key=lambda match: match.score,
        reverse=True,
    )
    by_id = {task.id: task for task in tasks}
    head = sorted(
        (score_task(reference, by_id[match.task_id]) for match in cheap[:REFINE_WIDTH]),
        key=lambda match: match.score,
        reverse=True,
    )
    refined_ids = {match.task_id for match in head}
    return head + [match for match in cheap if match.task_id not in refined_ids]


def rank_tasks(spoken: str | None, tasks: list, *, limit: int = MAX_CANDIDATES) -> list[TaskMatch]:
    return _ranked(SpokenReference.parse(spoken), tasks)[:limit]


def match_task(
    spoken: str | None,
    tasks: list,
    *,
    limit: int = MAX_CANDIDATES,
) -> MatchOutcome:
    if not tasks:
        return MatchOutcome(resolved_task_id=None, candidates=[], confidence=0.0)

    reference = SpokenReference.parse(spoken)
    ranked = _ranked(reference, tasks)
    best = ranked[0]
    runner_up = ranked[1].score if len(ranked) > 1 else 0.0

    plausible = [match for match in ranked if match.score >= CANDIDATE_THRESHOLD][:limit]

    if not reference:
        return MatchOutcome(None, ranked[:limit], 0.0)

    if best.score >= RESOLVE_THRESHOLD and (best.score - runner_up) >= AMBIGUITY_MARGIN:
        return MatchOutcome(best.task_id, [best], best.score)

    if plausible:
        return MatchOutcome(None, plausible, best.score)

    return MatchOutcome(None, ranked[: min(3, limit)], best.score)


_ORDINAL_WORDS: dict[str, int] = {
    "اول": 1, "اولى": 1, "اوله": 1, "واحد": 1, "وحده": 1, "first": 1, "1st": 1, "one": 1,
    "ثاني": 2, "ثانيه": 2, "تاني": 2, "تانيه": 2, "second": 2, "2nd": 2, "two": 2,
    "ثالث": 3, "ثالثه": 3, "تالت": 3, "تالته": 3, "third": 3, "3rd": 3, "three": 3,
    "رابع": 4, "رابعه": 4, "fourth": 4, "4th": 4, "four": 4,
    "خامس": 5, "خامسه": 5, "fifth": 5, "5th": 5, "five": 5,
    "سادس": 6, "سادسه": 6, "sixth": 6, "6th": 6, "six": 6,
    "سابع": 7, "سابعه": 7, "seventh": 7, "7th": 7, "seven": 7,
    "ثامن": 8, "ثامنه": 8, "eighth": 8, "8th": 8, "eight": 8,
    "تاسع": 9, "تاسعه": 9, "ninth": 9, "9th": 9, "nine": 9,
    "عاشر": 10, "عاشره": 10, "tenth": 10, "10th": 10, "ten": 10,
}

_TASK_HEADS = ("مهم", "بند", "شغل", "task", "item", "activity")

_OTHER_HEADS = _LEVEL_HEADS + _BUILDING_HEADS + ("غرف", "room", "شقه", "unit", "zone")

_NUMBER_HEADS = ("رقم", "number", "no")

_SHORT_UTTERANCE_WORDS = 4


def task_position(spoken: str | None) -> int | None:
    normalized = normalize(spoken)
    if not normalized:
        return None
    words = normalized.split()

    def value(word: str) -> int | None:
        for prefix in ("وال", "بال", "لل", "فال", "ال", "و", "ب", "ل"):
            if word.startswith(prefix) and word[len(prefix):] in _ORDINAL_WORDS:
                return _ORDINAL_WORDS[word[len(prefix):]]
        if word in _ORDINAL_WORDS:
            return _ORDINAL_WORDS[word]
        if word.isdigit() and 1 <= int(word) <= 999:
            return int(word)
        return None

    for index, word in enumerate(words):
        position = value(word)
        if position is None:
            continue
        neighbours = words[max(0, index - 2):index] + words[index + 1:index + 3]
        if any(_has_head(other, _OTHER_HEADS) for other in neighbours):
            continue
        if any(
            _has_head(other, _TASK_HEADS) or _has_head(other, _NUMBER_HEADS)
            for other in neighbours
        ):
            return position
        if len(words) <= _SHORT_UTTERANCE_WORDS and not word.isdigit():
            return position
    return None


def match_by_position(spoken: str | None, tasks: list) -> object | None:
    position = task_position(spoken)
    if position is None or not 1 <= position <= len(tasks):
        return None
    return tasks[position - 1]
