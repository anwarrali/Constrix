from __future__ import annotations

import re
from pathlib import Path

from app.core.config import settings
from app.services.file_intelligence import identify_format
from app.services.file_storage import EXTENSION_FORMATS, MAX_UPLOAD_BYTES, UPLOAD_RULES
from app.services.ingestion.errors import (
    CONTENT_MISMATCH, EMPTY_FILE, FILE_TOO_LARGE, UNSUPPORTED_FILE_TYPE, IngestionRejected,
)

INGEST_CATEGORY = "ingest"

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
_LEADING_DOTS = re.compile(r"^\.+")


def sanitize_filename(raw: str | None) -> str:
    leaf = Path((raw or "file").replace("\\", "/")).name
    cleaned = _UNSAFE.sub("_", leaf)
    cleaned = _LEADING_DOTS.sub("", cleaned)
    return (cleaned or "file")[:200]


def size_limit_for(category: str = INGEST_CATEGORY) -> int:
    if category == "ifc":
        return settings.IFC_MAX_FILE_MB * 1024 * 1024
    if category == INGEST_CATEGORY:
        return settings.INGESTION_MAX_FILE_MB * 1024 * 1024
    return MAX_UPLOAD_BYTES


def accepted_extensions(category: str = INGEST_CATEGORY) -> list[str]:
    return sorted(UPLOAD_RULES.get(category, {}))


def validate_bytes(*, filename: str, payload: bytes,
                   category: str = INGEST_CATEGORY) -> str:
    if not payload:
        raise IngestionRejected(EMPTY_FILE, f"{filename!r} is empty")

    limit = size_limit_for(category)
    if len(payload) > limit:
        raise IngestionRejected(
            FILE_TOO_LARGE, f"{filename!r} is {len(payload)} bytes, over {limit}",
        )

    extension = Path(sanitize_filename(filename)).suffix.lower()
    rules = UPLOAD_RULES.get(category, {})
    if extension not in rules:
        raise IngestionRejected(
            UNSUPPORTED_FILE_TYPE, f"{extension or '(no extension)'} is not accepted",
        )

    if extension == ".txt":
        return identify_format(payload[: 1024 * 1024], extension)

    allowed = EXTENSION_FORMATS.get(extension)
    detected = identify_format(payload[: 1024 * 1024], extension)
    if not allowed or detected not in allowed:
        raise IngestionRejected(
            CONTENT_MISMATCH,
            f"{filename!r} claims {extension} but its bytes are {detected}",
        )
    return detected
