from __future__ import annotations

import logging

from app.core.config import settings
from app.services.ingestion import archives
from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import BaseProcessor, ProcessorContext, ProcessorOutcome
from app.services.ingestion.errors import (
    ARCHIVE_NESTING_LIMIT, EXTRACTION_FAILED, IngestionRejected, ProcessingError,
)
from app.services.ingestion.state import PARTIAL, READY

logger = logging.getLogger("uvicorn.error").getChild("ingestion.zip")


class ZipPackageProcessor(BaseProcessor):
    name = "zip-package"
    categories = frozenset({FileCategory.ZIP_PACKAGE})
    extracts_text = False

    def process(self, context: ProcessorContext) -> ProcessorOutcome:
        self.validate(context)
        from app.services.ingestion import pipeline

        if context.depth >= settings.INGESTION_ZIP_MAX_DEPTH:
            details = {
                "limitation": (
                    "Archives nested deeper than the configured limit are stored "
                    "but not expanded."
                ),
                "depth": context.depth,
                "maxDepth": settings.INGESTION_ZIP_MAX_DEPTH,
            }
            return ProcessorOutcome.partial(
                ARCHIVE_NESTING_LIMIT,
                self.envelope(context, details, extraction="NONE"),
                detail=f"depth {context.depth} reached the nesting limit",
            )

        try:
            with context.storage.local_path(context.file.storage_key) as path:
                archive = archives.open_archive(path)
                with archive:
                    inspection = archives.inspect(archive)
                    registered, rejected = self._register_members(
                        context, archive, inspection, pipeline,
                    )
        except IngestionRejected as exc:
            raise ProcessingError(exc.code, exc.detail) from exc
        except ProcessingError:
            raise
        except Exception as exc:
            raise ProcessingError(EXTRACTION_FAILED, f"{type(exc).__name__}: {exc}") from exc

        skipped = [dict(item) for item in inspection.skipped] + rejected
        details = {
            "entryCount": len(inspection.entries),
            "registeredCount": len(registered),
            "skippedCount": len(skipped),
            "declaredUncompressedBytes": inspection.total_declared_size,
            "skipped": skipped[:100],
            "members": [
                {
                    "fileId": str(child.id),
                    "name": child.original_filename,
                    "category": child.file_category,
                    "documentKind": child.document_kind,
                }
                for child in registered[:200]
            ],
        }
        envelope = self.envelope(context, details, extraction="PACKAGE")
        if skipped:
            return ProcessorOutcome(
                status=PARTIAL, metadata=envelope, children=registered,
                error_code=EXTRACTION_FAILED,
                error_message=f"{len(skipped)} of {len(inspection.entries) + len(inspection.skipped)} entries were not registered",
            )
        return ProcessorOutcome(status=READY, metadata=envelope, children=registered)

    def _register_members(self, context, archive, inspection, pipeline):
        registered = []
        rejected = []
        limit = settings.INGESTION_ZIP_MAX_ENTRY_MB * 1024 * 1024
        for entry in inspection.entries:
            try:
                payload = archives.read_entry(archive, entry, limit=limit)
                child = pipeline.register_bytes(
                    context.db,
                    project_id=context.file.project_id,
                    uploader_id=context.file.uploaded_by_id,
                    filename=entry.filename,
                    payload=payload,
                    parent=context.file,
                    depth=context.depth + 1,
                    package_path=entry.name,
                )
            except IngestionRejected as exc:
                rejected.append({"name": entry.name, "reason": exc.code})
                continue
            except Exception:
                logger.exception("[Ingestion] package member %r failed", entry.name)
                rejected.append({"name": entry.name, "reason": EXTRACTION_FAILED})
                continue
            registered.append(child)

        for child in registered:
            pipeline.run(context.db, child, depth=context.depth + 1)
        return registered, rejected
