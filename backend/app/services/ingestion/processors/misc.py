from __future__ import annotations

from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import BaseProcessor, ProcessorContext, ProcessorOutcome
from app.services.ingestion.errors import (
    EXTRACTION_FAILED, FORMAT_NOT_PARSED, NO_PROCESSOR, ProcessingError,
)

SAMPLE_CHARACTERS = 4000
TEXT_READ_BYTES = 256 * 1024


class DrawingProcessor(BaseProcessor):
    name = "drawing"
    categories = frozenset({FileCategory.DRAWING})
    extracts_text = False

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        details = {
            "limitation": (
                "Drawings are stored and downloadable; no geometry, layer or "
                "annotation data is extracted. DWG is a closed binary format "
                "requiring a licensed SDK or an external converter."
            ),
            "nextStep": (
                "DXF is the cheaper first step if drawing extraction becomes "
                "necessary; it is text-based and documented."
            ),
        }
        return ProcessorOutcome.partial(
            FORMAT_NOT_PARSED,
            self.envelope(context, details, extraction="NONE"),
            detail="drawing formats are not parsed",
        )


class ImageProcessor(BaseProcessor):
    name = "image"
    categories = frozenset({FileCategory.IMAGE})
    extracts_text = False

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        details = {
            "limitation": (
                "Images are evidence. No vision extraction or OCR is implemented."
            ),
        }
        return ProcessorOutcome.ready(
            self.envelope(context, details, extraction="NONE")
        )


class TextProcessor(BaseProcessor):
    name = "text"
    categories = frozenset({FileCategory.TEXT})
    extracts_text = True

    def extract(self, context: ProcessorContext) -> dict:
        try:
            handle = context.storage.open(context.file.storage_key)
        except (OSError, ValueError) as exc:
            raise ProcessingError(EXTRACTION_FAILED, f"{type(exc).__name__}: {exc}") from exc
        try:
            with handle:
                payload = handle.read(TEXT_READ_BYTES)
        except OSError as exc:
            raise ProcessingError(EXTRACTION_FAILED, f"{type(exc).__name__}: {exc}") from exc
        return {"text": payload.decode("utf-8", errors="replace")}

    def normalize(self, raw: dict, context: ProcessorContext) -> dict:
        text = (raw.get("text") or "").strip()
        return {
            "textCharacters": len(text),
            "textSample": text[:SAMPLE_CHARACTERS] or None,
            "truncated": context.file.file_size_bytes > TEXT_READ_BYTES,
        }


class PassthroughProcessor(BaseProcessor):
    name = "passthrough"
    categories = frozenset({FileCategory.OTHER})
    extracts_text = False

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        details = {
            "limitation": (
                "No processor claims this file category. The file is stored, "
                "downloadable and classified; nothing was extracted from it."
            ),
            "detectedFormat": context.file.detected_format,
        }
        return ProcessorOutcome.partial(
            NO_PROCESSOR,
            self.envelope(context, details, extraction="NONE"),
            detail=f"no processor for category {context.file.file_category}",
        )
