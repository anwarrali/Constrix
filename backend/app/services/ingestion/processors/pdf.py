from __future__ import annotations

from app.core.config import settings
from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import BaseProcessor, ProcessorContext, ProcessorOutcome
from app.services.ingestion.errors import EXTRACTION_FAILED, NO_TEXT_LAYER, ProcessingError

SAMPLE_PAGES = 3
SAMPLE_CHARACTERS = 4000


class PDFProcessor(BaseProcessor):
    name = "pdf"
    categories = frozenset({FileCategory.PDF})
    extracts_text = True

    def extract(self, context: ProcessorContext) -> dict:
        try:
            from pypdf import PdfReader
        except ImportError as exc:  # pragma: no cover - pypdf is a hard requirement
            raise ProcessingError(EXTRACTION_FAILED, f"pypdf unavailable: {exc}") from exc

        try:
            with context.storage.local_path(context.file.storage_key) as path:
                reader = PdfReader(str(path))
                page_count = len(reader.pages)
                capped = min(page_count, settings.RAG_MAX_PAGES)
                sample_pages = reader.pages[:SAMPLE_PAGES]
                sample = "\n".join((page.extract_text() or "") for page in sample_pages)
                info = reader.metadata or {}
                title = str(info.get("/Title") or "").strip() or None
        except ProcessingError:
            raise
        except Exception as exc:
            raise ProcessingError(EXTRACTION_FAILED, f"{type(exc).__name__}: {exc}") from exc

        return {
            "page_count": page_count,
            "indexable_pages": capped,
            "sample": sample,
            "title": title,
        }

    def normalize(self, raw: dict, context: ProcessorContext) -> dict:
        sample = (raw.get("sample") or "").strip()
        return {
            "pageCount": raw.get("page_count"),
            "indexablePages": raw.get("indexable_pages"),
            "hasTextLayer": bool(sample),
            "textSampleCharacters": len(sample),
            "textSample": sample[:SAMPLE_CHARACTERS] or None,
            "embeddedTitle": raw.get("title"),
        }

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        self.validate(context)
        details = self.normalize(self.extract(context), context)
        envelope = self.envelope(
            context, details, extraction="TEXT" if details["hasTextLayer"] else "NONE",
        )
        if not details["hasTextLayer"]:
            return ProcessorOutcome.partial(
                NO_TEXT_LAYER, envelope,
                detail=f"{details['pageCount']} page(s), no extractable characters",
            )
        return ProcessorOutcome.ready(envelope)
