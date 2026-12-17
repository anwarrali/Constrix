from __future__ import annotations

from app.models.ingestion import IngestedFile
from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import ProcessorContext
from app.services.ingestion.errors import ProcessingError
from app.services.private_storage import private_storage
from app.services.rag.pdf_text import DocumentTextError, PageText, extract_pages

EXTRACTION_TEXT = "TEXT"

SUPPORTED_CATEGORIES = frozenset({
    FileCategory.PDF, FileCategory.DOCX, FileCategory.XLSX, FileCategory.TEXT,
})


def extraction_kind(file: IngestedFile) -> str | None:
    metadata = file.metadata_json or {}
    value = metadata.get("extraction")
    return str(value) if value else None


def is_indexable(file: IngestedFile) -> bool:
    if extraction_kind(file) != EXTRACTION_TEXT:
        return False
    try:
        return FileCategory(file.file_category) in SUPPORTED_CATEGORIES
    except ValueError:
        return False


def why_not_indexable(file: IngestedFile) -> str:
    kind = extraction_kind(file)
    if kind is None:
        return (
            "This file has not finished processing yet, so there is nothing to index. "
            "Wait for processing to complete, then try again."
        )
    if kind != EXTRACTION_TEXT:
        limitation = ((file.metadata_json or {}).get("details") or {}).get("limitation")
        base = (
            f"No readable text was extracted from this file "
            f"({file.file_category.lower()}), so it cannot be indexed."
        )
        return f"{base} {limitation}"[:500] if limitation else base
    return (
        f"Text was extracted from this file, but indexing {file.file_category} "
        "files is not supported yet."
    )


def _context(db, file: IngestedFile) -> ProcessorContext:
    return ProcessorContext(db=db, file=file, storage=private_storage, depth=0)


def _pdf_pages(db, file: IngestedFile) -> list[PageText]:
    with private_storage.local_path(file.storage_key) as path:
        if not path.is_file():
            raise DocumentTextError("The stored file is missing from storage")
        return extract_pages(path)


def _single_page(text: str) -> list[PageText]:
    cleaned = (text or "").strip()
    if not cleaned:
        raise DocumentTextError(
            "The file contained no readable text when it was read back for indexing"
        )
    return [PageText(page_number=1, text=cleaned)]


def _processor_text(db, file: IngestedFile, processor) -> list[PageText]:
    try:
        raw = processor.extract(_context(db, file))
    except ProcessingError as error:
        raise DocumentTextError(
            f"The file could not be read for indexing ({error.code})"
        ) from error
    except Exception as error:  # pragma: no cover - defensive
        raise DocumentTextError(f"The file could not be read for indexing: {error}") from error
    return _single_page(raw.get("text", ""))


def pages_for(db, file: IngestedFile) -> list[PageText]:
    if not is_indexable(file):
        raise DocumentTextError(why_not_indexable(file))

    category = FileCategory(file.file_category)
    if category is FileCategory.PDF:
        return _pdf_pages(db, file)

    if category is FileCategory.DOCX:
        from app.services.ingestion.processors.office import DocxProcessor

        return _processor_text(db, file, DocxProcessor())

    if category is FileCategory.XLSX:
        from app.services.rag.xlsx_text import extract_pages as extract_xlsx_pages

        with private_storage.local_path(file.storage_key) as path:
            return extract_xlsx_pages(path)

    from app.services.ingestion.processors.misc import TextProcessor

    return _processor_text(db, file, TextProcessor())
