"""Conservative deterministic extraction for plainly labelled document facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from app.services.rag.retrieval import RetrievedChunk
from app.services.rag.validation import QUALIFIER


@dataclass(frozen=True)
class ExtractedFact:
    excerpt: str
    chunk_position: int


def _kind(question: str) -> str | None:
    text = " ".join(question.casefold().split())
    if re.search(r"\bproject\s+(?:id|identifier|reference)\b|(?:معرف|رقم)\s+المشروع", text):
        return "PROJECT_ID"
    if re.search(r"\bproject\s+name\b|\bname\s+of\s+the\s+project\b|اسم\s+المشروع", text):
        return "PROJECT_NAME"
    if re.search(r"\b(?:project\s+)?location\b|\bwhere\s+is\b.*\blocated\b|موقع\s+المشروع", text):
        return "LOCATION"
    if re.search(r"\b(?:gross|total)?\s*floor\s+area\b|مساحة\s+(?:الطابق|المبنى|الأرضيات)", text):
        return "FLOOR_AREA"
    if re.search(r"\bhow\s+many\s+(?:floors?|storeys?|stories?|levels?)\b|\bnumber\s+of\s+floors?\b|كم\s+طابق", text):
        return "FLOOR_COUNT"
    if re.search(r"\bconcrete\b.*\b(?:strength|grade|class|specified|required)\b|\b(?:strength|grade|class)\b.*\bconcrete\b|مقاومة\s+الخرسانة", text):
        return "CONCRETE_STRENGTH"
    return None


def _parts(content: str) -> list[str]:
    parts = []
    for line in content.splitlines():
        for sentence in re.split(r"(?<!\d)[.!?](?!\d)\s+", line):
            sentence = " ".join(sentence.split()).strip()
            if sentence:
                parts.append(sentence)
    return parts


def _matches(kind: str, excerpt: str) -> bool:
    text = excerpt.casefold()
    if kind == "PROJECT_ID":
        return bool(re.search(r"\bproject\s+(?:id|identifier|reference)\s*[:#-]", text))
    if kind == "LOCATION":
        return "location" in text or bool(re.search(r"\b(?:site|located)\s+in\b", text))
    if kind == "FLOOR_AREA":
        return bool(re.search(r"\bfloor\s+area\b", text) and re.search(r"\b\d+(?:[.,]\d+)?\s*m(?:2|²)\b", text))
    if kind == "FLOOR_COUNT":
        return bool(
            re.search(r"\b(?:floors?|storeys?|stories?|levels?)\b", text)
            and re.search(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)(?:-\w+)?\b", text)
        )
    if kind == "CONCRETE_STRENGTH":
        return "concrete" in text and bool(re.search(r"\bc\s*\d{2,3}(?:\s*/\s*\d{2,3})?\b", text))
    if kind == "PROJECT_NAME":
        if re.search(r"\bproject\s+name\s*[:#-]", text):
            return True
        # Many specifications put the name in a short title line rather than
        # a labelled field.  Restrict this fallback to title-like uppercase
        # text so ordinary prose cannot be mistaken for a project name.
        return (
            3 <= len(excerpt) <= 120
            and excerpt == excerpt.upper()
            and bool(re.search(r"[A-Z]{2}", excerpt))
            and not re.search(r"\b(?:PAGE|REV|DOCUMENT|PROJECT ID|SPECIFICATION)\b", excerpt)
        )
    return False


def extract_plain_fact(
    question: str, chunks: Sequence[RetrievedChunk]
) -> ExtractedFact | None:
    """Return an exact source excerpt for a recognized, plainly stated fact."""
    kind = _kind(question)
    if kind is None:
        return None
    for position, item in enumerate(chunks, start=1):
        for excerpt in _parts(item.chunk.content):
            if _matches(kind, excerpt) and not QUALIFIER.search(excerpt):
                # A qualified statement ("only for blinding", "not approved")
                # is not a plain fact; it goes through the validated path.
                return ExtractedFact(excerpt=excerpt, chunk_position=position)
    return None


_SENSITIVE_LITERAL_GROUPS = (
    ("passport", "passport number", "جواز السفر", "رقم الجواز"),
    ("social security", "ssn", "رقم الضمان"),
    ("bank account", "iban", "حساب بنكي"),
)


def missing_sensitive_literal(question: str, chunks: Sequence[RetrievedChunk]) -> bool:
    """Refuse sensitive identifiers when their literal subject is absent.

    This is intentionally narrow.  It prevents a generative model from being
    asked to improvise a passport or financial identifier, without pretending
    that arbitrary semantic absence can be proven by keyword matching.
    """
    query = question.casefold()
    corpus = "\n".join(item.chunk.content for item in chunks).casefold()
    for group in _SENSITIVE_LITERAL_GROUPS:
        if any(term in query for term in group):
            return not any(term in corpus for term in group)
    return False
