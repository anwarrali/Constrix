"""Deterministic, conservative evidence acceptance; no verifier model.

Only verbatim extractive claims are accepted. Conflict detection is applied
after support is established and only to the property the question/claim is
about, so an unrelated difference cannot suppress a supported answer.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(' .,:;!?"“”\'\n')


def supported_sentences(content):
    return {normalized(part) for part in re.split(r"(?<!\d)[.!?](?!\d)\s+|\n", content)} | {normalized(content)}


def _verbatim_excerpt(claim: str, content: str) -> bool:
    """Whether a model claim is an exact excerpt of the cited passage.

    The prompt asks for verbatim *excerpts*, not necessarily whole sentences.
    Requiring equality with a sentence made correct replies such as
    ``320 m2 [1]`` fail even though those exact bytes were in passage 1.  A
    normalized substring remains extractive: it cannot introduce a name,
    number, or assertion absent from the source.
    """
    if len(claim) < 2 or not re.search(r"[\w\d]", claim):
        return False
    for sentence in supported_sentences(content):
        if claim not in sentence:
            continue
        # A part of a sentence is only as true as the rest allows: "approved"
        # out of "not approved", or "C30" out of "C30 only for blinding",
        # inverts or widens the source. Reject an excerpt that leaves such a
        # qualifier behind; a whole-sentence quote is always acceptable.
        remainder = sentence.replace(claim, " ", 1)
        if not QUALIFIER.search(remainder):
            return True
    return False


#: Words whose omission changes what a sentence asserts (negation, exception,
#: restricted applicability), English and Arabic.
QUALIFIER = re.compile(
    r"\b(?:not|no|never|none|nor|without|except|excluding|unless|only|solely|"
    r"cannot|can't|isn't|aren't|wasn't|weren't|don't|doesn't|shall\s+not|must\s+not)\b|"
    r"(?:^|\s)(?:لا|ليس|ليست|غير|بدون|عدا|إلا|الا|فقط|سوى|ممنوع)(?:\s|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Conflict:
    property_name: str
    values: tuple[str, ...]
    chunk_ids: tuple[int, ...]
    excerpts: tuple[str, ...]


_LOCATOR = re.compile(r'^\[Sheet\s+"[^"]+"\s*\|\s*Cells\s+[^]]+\]\s*', re.I)
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"


def _property_values(text: str) -> list[tuple[str, str]]:
    """Construction values whose differing alternatives must not be guessed."""
    clean = _LOCATOR.sub("", normalized(text))
    found: list[tuple[str, str]] = []
    if re.search(r"\b(?:concrete|strength class|concrete grade)\b", clean):
        match = re.search(r"\bc\s*\d{2,3}(?:\s*/\s*\d{2,3})?\b", clean, re.I)
        if match:
            found.append(("Concrete strength", re.sub(r"\s+", "", match.group(0)).upper()))
    if "insulation" in clean:
        match = re.search(r"\b\d+(?:[.,]\d+)?\s*mm\b", clean, re.I)
        if match:
            found.append(("Insulation thickness", match.group(0).replace(" ", "")))
    if re.search(r"\b(?:uw|u[- ]?value|thermal transmittance)\b", clean) and "window" in clean:
        match = re.search(r"\b(?:uw|u[- ]?value|thermal transmittance)\D{0,24}(\d+(?:[.,]\d+)?)", clean)
        if match:
            found.append(("Window Uw", match.group(1).replace(",", ".")))
    if re.search(r"\b(?:completion|finish)\b", clean):
        match = re.search(
            rf"\b(?:{_MONTH})\s+\d{{1,2}}(?:st|nd|rd|th)?[,]?\s+\d{{4}}\b|"
            rf"\b\d{{1,2}}\s+(?:{_MONTH})\s+\d{{4}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b",
            clean,
        )
        if match:
            found.append(("Completion date", normalized(match.group(0))))
    return found


def _properties_requested(question: str, claims: list[str]) -> set[str]:
    text = normalized(question + " " + " ".join(claims))
    requested: set[str] = set()
    if re.search(r"\b(?:concrete|strength class|concrete grade)\b", text):
        requested.add("Concrete strength")
    if "insulation" in text:
        requested.add("Insulation thickness")
    if re.search(r"\b(?:window|uw|u[- ]?value|thermal transmittance)\b", text):
        requested.add("Window Uw")
    if re.search(r"\b(?:completion|finish date|completion date)\b", text):
        requested.add("Completion date")
    if requested:
        return requested
    if re.search(
        r"\b(?:conflicts?|conflicting|discrepancy|discrepancies|differences?)\b|"
        r"(?:تعارضات?|اختلافات?|تناقضات?|فروقات)",
        text,
    ):
        return {"*"}
    return requested


def find_conflicts(question: str, claims: list[str], chunks) -> list[Conflict]:
    requested = _properties_requested(question, claims)
    if not requested:
        return []
    evidence: dict[str, dict[str, tuple[int, str]]] = {}
    for chunk_id, item in enumerate(chunks, start=1):
        for excerpt in re.split(r"(?<!\d)[.!?](?!\d)\s+|\n", item.chunk.content):
            excerpt = excerpt.strip()
            if not excerpt:
                continue
            for property_name, value in _property_values(excerpt):
                if "*" not in requested and property_name not in requested:
                    continue
                evidence.setdefault(property_name, {}).setdefault(value, (chunk_id, excerpt))

    conflicts: list[Conflict] = []
    for property_name, values in evidence.items():
        if len(values) >= 2:
            conflicts.append(Conflict(
                property_name=property_name,
                values=tuple(values),
                chunk_ids=tuple(item[0] for item in values.values()),
                excerpts=tuple(item[1] for item in values.values()),
            ))
    return conflicts


def _structured_reply(reply: str) -> str | None:
    # The structured contract is an object with a single `claims` member.
    # Spreadsheet excerpts legitimately begin with `[Sheet ...]`; treating
    # every leading square bracket as JSON made all such evidence invalid.
    if not reply.startswith("{"):
        return reply
    try:
        payload = json.loads(reply)
        if set(payload) != {"claims"} or not payload["claims"]:
            return None
        fragments = []
        for claim in payload["claims"]:
            if set(claim) != {"quote", "citations"} or not isinstance(claim["quote"], str):
                return None
            if not claim["citations"] or any(type(i) is not int for i in claim["citations"]):
                return None
            fragments.append(claim["quote"] + " " + " ".join(f"[{i}]" for i in claim["citations"]))
        return "\n".join(fragments)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def validate(reply, chunks, *, question: str = ""):
    reply = _structured_reply(reply)
    if reply is None:
        return "INVALID_OUTPUT", [], []

    used = set()
    claims: list[str] = []
    end = 0
    for match in re.finditer(r"(.*?)(\[\d+\](?:\s*\[\d+\])*)", reply, flags=re.S):
        claim = normalized(match[1])
        ids = [int(i) for i in re.findall(r"\[(\d+)\]", match[2])]
        if not claim or any(i < 1 or i > len(chunks) for i in ids):
            return "UNSUPPORTED", [], []
        # Models sometimes over-cite two passages that repeat the same value.
        # Keep only citations that actually contain the verbatim claim rather
        # than rejecting a supported claim or returning an irrelevant page.
        supporting_ids = [
            i for i in ids if _verbatim_excerpt(claim, chunks[i - 1].chunk.content)
        ]
        if not supporting_ids:
            return "UNSUPPORTED", [], []
        used.update(supporting_ids)
        claims.append(claim)
        end = match.end()
    if not used or normalized(reply[end:]):
        return "UNSUPPORTED", [], []

    conflicts = find_conflicts(question, claims, chunks)
    if conflicts:
        return "CONFLICTING_EVIDENCE", sorted(used), conflicts
    return "SUPPORTED_EXCERPTS", sorted(used), []
