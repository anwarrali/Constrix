from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import models  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.db.database import SessionLocal  # noqa: E402
from app.models.attachment import Attachment  # noqa: E402
from app.models.document import Document  # noqa: E402

PRIVATE_SCHEME = "private://"

ALREADY_PRIVATE_SCHEMES = (PRIVATE_SCHEME, "protected://")


def public_relative_path(file_url: str | None) -> str | None:
    if not file_url or file_url.startswith(ALREADY_PRIVATE_SCHEMES):
        return None
    path_part = urlparse(file_url).path if "://" in file_url else file_url
    path_part = unquote(path_part)
    marker = "/uploads/"
    relative = path_part.split(marker, 1)[1] if marker in path_part else path_part.lstrip("/")
    return relative or None


def _within(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def migrate_row(row, *, dry_run: bool) -> str:
    relative = public_relative_path(row.file_url)
    if relative is None:
        return "already-private"

    public_root = Path(settings.UPLOAD_DIR).resolve()
    private_root = Path(settings.PRIVATE_UPLOAD_DIR).resolve()
    source = public_root / relative
    target = private_root / relative

    if not _within(public_root, source) or not _within(private_root, target):
        return "unsafe-path"

    already_there = target.exists()
    if not source.exists() and not already_there:
        return "missing"

    if dry_run:
        return "would-move"

    if not already_there:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    row.storage_key = relative
    row.file_url = f"{PRIVATE_SCHEME}{relative}"
    return "moved"


def run(*, dry_run: bool) -> int:
    session = SessionLocal()
    counts: dict[str, int] = {}
    moved_sources: list[Path] = []
    public_root = Path(settings.UPLOAD_DIR).resolve()

    try:
        documents = session.query(Document).all()
        attachments = session.query(Attachment).all()

        for row in [*documents, *attachments]:
            relative = public_relative_path(row.file_url)
            outcome = migrate_row(row, dry_run=dry_run)
            counts[outcome] = counts.get(outcome, 0) + 1
            if outcome == "moved" and relative:
                moved_sources.append(public_root / relative)
            if outcome in {"missing", "unsafe-path"}:
                print(f"  {outcome}: {type(row).__name__} {row.id} -> {row.file_url}")

        if dry_run:
            session.rollback()
        else:
            session.commit()
            for source in moved_sources:
                source.unlink(missing_ok=True)
    finally:
        session.close()

    print("\nResult:")
    for outcome in sorted(counts):
        print(f"  {outcome}: {counts[outcome]}")
    failures = counts.get("missing", 0) + counts.get("unsafe-path", 0)
    if failures:
        print(
            f"\n{failures} row(s) could not be migrated. They keep their old value and "
            "their download endpoint will report the file as unavailable, which is "
            "accurate — the bytes are not where the row says they are."
        )
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Report what would move without copying anything or writing to the database.",
    )
    args = parser.parse_args()
    print(f"Public root : {settings.UPLOAD_DIR}")
    print(f"Private root: {settings.PRIVATE_UPLOAD_DIR}")
    print(f"Mode        : {'dry run' if args.dry_run else 'apply'}\n")
    return run(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
