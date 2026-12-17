from __future__ import annotations

from app.services.ingestion.processors.ifc import IFCProcessor
from app.services.ingestion.processors.misc import (
    DrawingProcessor, ImageProcessor, PassthroughProcessor, TextProcessor,
)
from app.services.ingestion.processors.office import (
    DocxProcessor, LegacyOfficeProcessor, XlsxProcessor,
)
from app.services.ingestion.processors.pdf import PDFProcessor
from app.services.ingestion.processors.zip_package import ZipPackageProcessor
from app.services.ingestion.registry import ProcessorRegistry

PROCESSOR_CLASSES = (
    IFCProcessor,
    PDFProcessor,
    DocxProcessor,
    XlsxProcessor,
    LegacyOfficeProcessor,
    DrawingProcessor,
    ImageProcessor,
    TextProcessor,
    ZipPackageProcessor,
)


def build_registry() -> ProcessorRegistry:
    registry = ProcessorRegistry()
    for factory in PROCESSOR_CLASSES:
        registry.register(factory())
    passthrough = PassthroughProcessor()
    registry.register(passthrough)
    registry.register_fallback(passthrough)
    return registry


__all__ = ["PROCESSOR_CLASSES", "build_registry"]
