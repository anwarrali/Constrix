from __future__ import annotations

from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import FileProcessor


class ProcessorRegistry:
    def __init__(self) -> None:
        self._by_category: dict[FileCategory, FileProcessor] = {}
        self._fallback: FileProcessor | None = None

    def register(self, processor: FileProcessor) -> FileProcessor:
        for category in processor.categories:
            existing = self._by_category.get(category)
            if existing is not None and existing is not processor:
                raise ValueError(
                    f"{category.value} is already handled by {existing.name!r}; "
                    f"{processor.name!r} cannot also claim it"
                )
            self._by_category[category] = processor
        return processor

    def register_fallback(self, processor: FileProcessor) -> FileProcessor:
        self._fallback = processor
        return processor

    def for_category(self, category: FileCategory) -> FileProcessor:
        processor = self._by_category.get(category)
        if processor is not None:
            return processor
        if self._fallback is None:  # pragma: no cover - the default registry sets one
            raise LookupError(f"No processor for {category.value} and no fallback")
        return self._fallback

    def select(self, file) -> FileProcessor:
        try:
            category = FileCategory(file.file_category)
        except ValueError:
            return self.for_category(FileCategory.OTHER)
        return self.for_category(category)

    @property
    def categories(self) -> frozenset[FileCategory]:
        return frozenset(self._by_category)
