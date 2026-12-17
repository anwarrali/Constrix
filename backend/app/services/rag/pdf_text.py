from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from app.core.config import settings


class DocumentTextError(Exception):
    pass


@dataclass(frozen=True)
class PageText:
    page_number: int
    text: str


def resolve_upload_path(file_url: str) -> Path:
    path_part = urlparse(file_url).path if "://" in file_url else file_url
    path_part = unquote(path_part)

    marker = "/uploads/"
    if marker in path_part:
        relative = path_part.split(marker, 1)[1]
    else:
        relative = path_part.lstrip("/")
    if not relative:
        raise DocumentTextError("The stored file location is empty or malformed")

    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise DocumentTextError("The stored file location is outside the upload directory")
    return candidate


def assert_indexable(path: Path) -> int:
    if not path.is_file():
        raise DocumentTextError("The document file is missing from storage")

    size = path.stat().st_size
    limit = settings.RAG_MAX_FILE_MB * 1024 * 1024
    if size > limit:
        raise DocumentTextError(
            f"The document is {size / 1024 / 1024:.1f} MB, above the "
            f"{settings.RAG_MAX_FILE_MB} MB indexing limit"
        )
    if size == 0:
        raise DocumentTextError("The document file is empty")

    with path.open("rb") as handle:
        if not handle.read(5).startswith(b"%PDF-"):
            raise DocumentTextError("Only PDF documents can be indexed")
    return size


def extract_pages(path: Path) -> list[PageText]:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:  # pragma: no cover - only in a build without pypdf
        raise DocumentTextError("PDF support is not installed on this server")

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise DocumentTextError("The document is password protected")
        total_pages = len(reader.pages)
    except DocumentTextError:
        raise
    except (PdfReadError, Exception) as error:
        raise DocumentTextError(f"The document could not be read as a PDF: {error}")

    if total_pages > settings.RAG_MAX_PAGES:
        raise DocumentTextError(
            f"The document has {total_pages} pages, above the "
            f"{settings.RAG_MAX_PAGES} page indexing limit"
        )

    pages: list[PageText] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        text = text.strip()
        if text:
            pages.append(PageText(page_number=index, text=text))

    if not pages:
        raise DocumentTextError(
            "This PDF has no extractable text layer — it is probably a scan. "
            "OCR is not supported yet."
        )
    return pages
