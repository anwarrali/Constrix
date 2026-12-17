from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from app.services.file_intelligence import capability_for, classify_document, identify_format


class FileCategory(str, enum.Enum):
    IFC = "IFC"
    PDF = "PDF"
    DOC = "DOC"
    DOCX = "DOCX"
    XLS = "XLS"
    XLSX = "XLSX"
    DRAWING = "DRAWING"
    IMAGE = "IMAGE"
    TEXT = "TEXT"
    ZIP_PACKAGE = "ZIP_PACKAGE"
    OTHER = "OTHER"


FORMAT_CATEGORY: dict[str, FileCategory] = {
    "IFC": FileCategory.IFC,
    "PDF": FileCategory.PDF,
    "DOC": FileCategory.DOC,
    "DOCX": FileCategory.DOCX,
    "XLS": FileCategory.XLS,
    "XLSX": FileCategory.XLSX,
    "DWG": FileCategory.DRAWING,
    "DXF": FileCategory.DRAWING,
    "JPEG": FileCategory.IMAGE,
    "PNG": FileCategory.IMAGE,
    "WEBP": FileCategory.IMAGE,
    "ZIP_CONTAINER": FileCategory.ZIP_PACKAGE,
    "TEXT": FileCategory.TEXT,
}

EXTENSION_CATEGORY: dict[str, FileCategory] = {
    ".ifc": FileCategory.IFC,
    ".pdf": FileCategory.PDF,
    ".doc": FileCategory.DOC,
    ".docx": FileCategory.DOCX,
    ".xls": FileCategory.XLS,
    ".xlsx": FileCategory.XLSX,
    ".dwg": FileCategory.DRAWING,
    ".dxf": FileCategory.DRAWING,
    ".jpg": FileCategory.IMAGE,
    ".jpeg": FileCategory.IMAGE,
    ".png": FileCategory.IMAGE,
    ".webp": FileCategory.IMAGE,
    ".zip": FileCategory.ZIP_PACKAGE,
    ".txt": FileCategory.TEXT,
}

OFFICE_ZIP_EXTENSIONS = {".docx", ".xlsx"}


@dataclass(frozen=True)
class FileClassification:
    category: FileCategory
    detected_format: str
    document_kind: str | None
    confidence: float
    source: str
    extension_mismatch: bool
    classification_json: dict

    @property
    def is_supported(self) -> bool:
        return self.category is not FileCategory.OTHER


def _extension_of(filename: str | None) -> str:
    return Path(filename or "").suffix.lower()


def classify_file(
    *,
    filename: str | None,
    head: bytes,
    text_sample: str | None = None,
    declared_type: str | None = None,
) -> FileClassification:
    extension = _extension_of(filename)
    detected = identify_format(head, extension)

    category = FORMAT_CATEGORY.get(detected)
    source = "FORMAT"
    if category is None:
        category = EXTENSION_CATEGORY.get(extension)
        source = "EXTENSION" if category else "NONE"
    if category is None:
        category = FileCategory.OTHER

    if category is FileCategory.ZIP_PACKAGE and extension in OFFICE_ZIP_EXTENSIONS:
        category = EXTENSION_CATEGORY[extension]
        source = "EXTENSION"

    expected = EXTENSION_CATEGORY.get(extension)
    mismatch = bool(expected and expected is not category)

    document = classify_document(
        filename=filename, content=head, extension=extension,
        text_sample=text_sample, declared_type=declared_type,
    )
    capability = capability_for(detected)

    payload = {
        "category": category.value,
        "categorySource": source,
        "detectedFormat": detected,
        "declaredExtension": extension or None,
        "extensionMismatch": mismatch,
        "documentKind": document.as_json(),
        "capability": {
            "textExtractable": capability.text_extractable,
            "indexable": capability.indexable,
            "destination": capability.destination,
            "handler": capability.handler,
            "limitation": capability.limitation,
        },
    }
    return FileClassification(
        category=category,
        detected_format=detected,
        document_kind=document.document_type,
        confidence=document.confidence,
        source=source,
        extension_mismatch=mismatch,
        classification_json=payload,
    )
