from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from sqlalchemy.orm import Session

from app.models.ingestion import IngestedFile
from app.services.ingestion.categories import FileCategory
from app.services.ingestion.state import FAILED, OUTCOME_STATUSES, PARTIAL, READY
from app.services.private_storage import PrivateStorage


@dataclass(frozen=True)
class ProcessorContext:
    db: Session
    file: IngestedFile
    storage: PrivateStorage
    depth: int = 0


@dataclass
class ProcessorOutcome:
    status: str
    metadata: dict = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    children: list[IngestedFile] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in OUTCOME_STATUSES:
            raise ValueError(f"{self.status!r} is not a processor outcome")
        if self.status in {PARTIAL, FAILED} and not self.error_code:
            raise ValueError(f"a {self.status} outcome must carry an error code")

    @classmethod
    def ready(cls, metadata: dict | None = None) -> "ProcessorOutcome":
        return cls(status=READY, metadata=metadata or {})

    @classmethod
    def partial(cls, code: str, metadata: dict | None = None,
                detail: str | None = None) -> "ProcessorOutcome":
        return cls(status=PARTIAL, metadata=metadata or {},
                   error_code=code, error_message=detail)

    @classmethod
    def failed(cls, code: str, detail: str | None = None,
               metadata: dict | None = None) -> "ProcessorOutcome":
        return cls(status=FAILED, metadata=metadata or {},
                   error_code=code, error_message=detail)


@runtime_checkable
class FileProcessor(Protocol):
    name: str
    categories: frozenset[FileCategory]

    def validate(self, context: ProcessorContext) -> None:
        pass

    def extract(self, context: ProcessorContext) -> dict:
        pass

    def normalize(self, raw: dict, context: ProcessorContext) -> dict:
        pass

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        pass


class BaseProcessor:
    name: str = "base"
    categories: frozenset[FileCategory] = frozenset()
    extracts_text: bool = False

    def validate(self, context: ProcessorContext) -> None:  # noqa: D102
        return None

    def extract(self, context: ProcessorContext) -> dict:  # noqa: D102
        return {}

    def normalize(self, raw: dict, context: ProcessorContext) -> dict:  # noqa: D102
        return dict(raw)

    def envelope(self, context: ProcessorContext, details: dict, *,
                 extraction: str) -> dict:
        return {
            "processor": self.name,
            "category": context.file.file_category,
            "extraction": extraction,
            "details": details,
        }

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        self.validate(context)
        details = self.normalize(self.extract(context), context)
        return ProcessorOutcome.ready(
            self.envelope(context, details,
                          extraction="TEXT" if self.extracts_text else "METADATA")
        )
