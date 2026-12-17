from __future__ import annotations

import re

ARABIC = "ar"
ENGLISH = "en"

_ARABIC_LETTERS = re.compile(r"[؀-ۿݐ-ݿ]")
_LATIN_LETTERS = re.compile(r"[A-Za-z]")

_ARABIC_SHARE_FOR_ARABIC_REPLY = 0.20


def reply_language(
    transcript: str | None, detected_language: str | None = None
) -> str:
    text = transcript or ""
    arabic = len(_ARABIC_LETTERS.findall(text))
    latin = len(_LATIN_LETTERS.findall(text))
    if arabic or latin:
        if arabic and arabic / (arabic + latin) >= _ARABIC_SHARE_FOR_ARABIC_REPLY:
            return ARABIC
        return ENGLISH

    tag = (detected_language or "").strip().lower()
    return ARABIC if tag.startswith("ar") else ENGLISH


def is_arabic(language: str | None) -> bool:
    return (language or "").lower().startswith("ar")
