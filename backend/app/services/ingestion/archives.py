from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from app.core.config import settings
from app.services.ingestion.errors import (
    ARCHIVE_CORRUPTED, ARCHIVE_EXPANSION_LIMIT, ARCHIVE_TOO_MANY_ENTRIES,
    ARCHIVE_UNSAFE_ENTRY, IngestionRejected,
)

_SYMLINK_MODE = 0o120000

READ_CHUNK_BYTES = 64 * 1024


@dataclass(frozen=True)
class ArchiveEntry:
    name: str
    filename: str
    directory: str
    declared_size: int
    compressed_size: int

    @property
    def compression_ratio(self) -> float:
        if self.compressed_size <= 0:
            return 1.0
        return self.declared_size / self.compressed_size


@dataclass(frozen=True)
class ArchiveInspection:
    entries: tuple[ArchiveEntry, ...]
    skipped: tuple[dict, ...]
    total_declared_size: int


def _is_unsafe_name(raw: str) -> str | None:
    if not raw or raw.endswith("/"):
        return None
    if "\x00" in raw:
        return "null byte in entry name"
    normalised = raw.replace("\\", "/")
    if normalised.startswith("/"):
        return "absolute path"
    if PureWindowsPath(raw).drive or PureWindowsPath(raw).is_absolute():
        return "absolute path"
    parts = PurePosixPath(normalised).parts
    if any(part == ".." for part in parts):
        return "parent directory traversal"
    return None


_CURRENT_DIR_PREFIX = re.compile(r"^(?:\./)+")


def safe_entry_name(raw: str) -> str:
    reason = _is_unsafe_name(raw)
    if reason:
        raise IngestionRejected(ARCHIVE_UNSAFE_ENTRY, f"{raw!r}: {reason}")
    return _CURRENT_DIR_PREFIX.sub("", raw.replace("\\", "/"))


def inspect(archive: zipfile.ZipFile) -> ArchiveInspection:
    max_entries = settings.INGESTION_ZIP_MAX_ENTRIES
    max_total = settings.INGESTION_ZIP_MAX_TOTAL_MB * 1024 * 1024
    max_entry = settings.INGESTION_ZIP_MAX_ENTRY_MB * 1024 * 1024
    max_ratio = settings.INGESTION_ZIP_MAX_RATIO

    infos = archive.infolist()
    if len(infos) > max_entries:
        raise IngestionRejected(
            ARCHIVE_TOO_MANY_ENTRIES,
            f"{len(infos)} entries exceeds the limit of {max_entries}",
        )

    entries: list[ArchiveEntry] = []
    skipped: list[dict] = []
    total = 0

    for info in infos:
        name = safe_entry_name(info.filename)

        if info.is_dir():
            continue
        if (info.external_attr >> 16) & 0o170000 == _SYMLINK_MODE:
            raise IngestionRejected(ARCHIVE_UNSAFE_ENTRY, f"{name!r}: symbolic link entry")

        leaf = PurePosixPath(name).name
        if name.startswith("__MACOSX/") or leaf.startswith("._") or leaf == ".DS_Store":
            skipped.append({"name": name, "reason": "ARCHIVE_METADATA"})
            continue
        if not leaf:
            skipped.append({"name": name, "reason": "NO_FILENAME"})
            continue
        if info.file_size == 0:
            skipped.append({"name": name, "reason": "EMPTY_ENTRY"})
            continue

        if info.file_size > max_entry:
            raise IngestionRejected(
                ARCHIVE_EXPANSION_LIMIT,
                f"{name!r} declares {info.file_size} bytes, over the per-entry limit",
            )
        total += info.file_size
        if total > max_total:
            raise IngestionRejected(
                ARCHIVE_EXPANSION_LIMIT,
                f"declared contents exceed {max_total} bytes",
            )

        entry = ArchiveEntry(
            name=name,
            filename=leaf,
            directory=str(PurePosixPath(name).parent) if PurePosixPath(name).parent != PurePosixPath(".") else "",
            declared_size=info.file_size,
            compressed_size=info.compress_size,
        )
        if entry.compression_ratio > max_ratio:
            raise IngestionRejected(
                ARCHIVE_EXPANSION_LIMIT,
                f"{name!r} compresses {entry.compression_ratio:.0f}:1, over the ratio limit",
            )
        entries.append(entry)

    return ArchiveInspection(
        entries=tuple(entries), skipped=tuple(skipped), total_declared_size=total,
    )


def open_archive(path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise IngestionRejected(ARCHIVE_CORRUPTED, str(exc)) from exc


def read_entry(archive: zipfile.ZipFile, entry: ArchiveEntry, *, limit: int) -> bytes:
    try:
        with archive.open(entry.name) as handle:
            chunks: list[bytes] = []
            remaining = limit + 1
            while remaining > 0:
                chunk = handle.read(min(READ_CHUNK_BYTES, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                chunks.append(chunk)
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError) as exc:
        raise IngestionRejected(ARCHIVE_CORRUPTED, f"{entry.name!r}: {exc}") from exc

    payload = b"".join(chunks)
    if len(payload) > limit:
        raise IngestionRejected(
            ARCHIVE_EXPANSION_LIMIT,
            f"{entry.name!r} produced more bytes than it declared",
        )
    return payload
