from __future__ import annotations

import logging
import uuid

from sqlalchemy.orm import Session

from app.models.ifc import IFCModelVersion
from app.models.ingestion import IngestedFile
from app.services.ingestion.categories import FileCategory
from app.services.ingestion.contracts import ProcessorOutcome
from app.services.ingestion.errors import PROCESSING_FAILED, FORMAT_NOT_PARSED
from app.services.ingestion.state import PARTIAL, PROCESSING, QUEUED, READY

logger = logging.getLogger("uvicorn.error").getChild("ingestion.ifc")

SOURCE_ENTITY_TYPE = "IFC_MODEL_VERSION"

IFC_STATUS_MAP: dict[str, str] = {
    "UPLOADED": QUEUED,
    "VALIDATING": PROCESSING,
    "QUEUED": QUEUED,
    "PARSING": PROCESSING,
    "BUILDING_HIERARCHY": PROCESSING,
    "EXTRACTING_ELEMENTS": PROCESSING,
    "EXTRACTING_PROPERTIES": PROCESSING,
    "QUALITY_CHECKS": PROCESSING,
    "ANALYZING": PROCESSING,
    "READY": READY,
    "READY_WITH_WARNINGS": PARTIAL,
    "FAILED": "FAILED",
    "ARCHIVED": PARTIAL,
}


def linked_version(db: Session, file: IngestedFile) -> IFCModelVersion | None:
    if file.source_entity_type != SOURCE_ENTITY_TYPE or not file.source_entity_id:
        return None
    return db.get(IFCModelVersion, file.source_entity_id)


def version_details(version: IFCModelVersion) -> dict:
    return {
        "ifcVersionId": str(version.id),
        "ifcModelGroupId": str(version.model_group_id),
        "ifcVersionNumber": version.version_number,
        "ifcSchema": version.ifc_schema,
        "authoringApplication": version.authoring_application,
        "entityCount": version.entity_count,
        "discipline": version.discipline,
        "isActive": version.is_active,
        "isBaseline": version.is_baseline,
        "ifcProcessingStatus": version.processing_status,
        "geometryStatus": version.geometry_status,
    }


def outcome_for_version(version: IFCModelVersion, envelope: dict) -> ProcessorOutcome:
    status = IFC_STATUS_MAP.get(version.processing_status)
    if status == READY:
        return ProcessorOutcome.ready(envelope)
    if status == "FAILED":
        return ProcessorOutcome.failed(
            version.parsing_error_code or PROCESSING_FAILED,
            detail=version.parsing_error_message,
            metadata=envelope,
        )
    return ProcessorOutcome.partial(
        version.parsing_error_code or FORMAT_NOT_PARSED,
        envelope,
        detail=f"IFC version is {version.processing_status}",
    )


def register_version(db: Session, version: IFCModelVersion) -> IngestedFile | None:
    try:
        existing = (
            db.query(IngestedFile)
            .filter(
                IngestedFile.source_entity_type == SOURCE_ENTITY_TYPE,
                IngestedFile.source_entity_id == version.id,
            )
            .first()
        )
        if existing is not None:
            return existing

        savepoint = db.begin_nested()
        file = IngestedFile(
            project_id=version.project_id,
            uploaded_by_id=version.uploaded_by_id,
            original_filename=version.original_filename[:255],
            normalized_filename=version.original_filename[:255],
            content_type="application/x-step",
            detected_format="IFC",
            file_category=FileCategory.IFC.value,
            document_kind="DRAWING",
            classification_json={
                "category": FileCategory.IFC.value,
                "categorySource": "IFC_SUBSYSTEM",
                "detectedFormat": "IFC",
            },
            file_size_bytes=version.file_size,
            storage_key=version.storage_key,
            checksum_sha256=version.file_hash,
            status=QUEUED,
            processor_name="ifc",
            source_entity_type=SOURCE_ENTITY_TYPE,
            source_entity_id=version.id,
        )
        db.add(file)
        try:
            db.flush()
        except Exception:
            savepoint.rollback()
            raise
        return file
    except Exception:
        logger.exception(
            "[Ingestion] could not register IFC version %s as a unified file", version.id,
        )
        return None


def backfill_project(db: Session, project_id: uuid.UUID) -> int:
    linked = {
        row[0]
        for row in db.query(IngestedFile.source_entity_id).filter(
            IngestedFile.project_id == project_id,
            IngestedFile.source_entity_type == SOURCE_ENTITY_TYPE,
        )
    }
    versions = (
        db.query(IFCModelVersion)
        .filter(IFCModelVersion.project_id == project_id)
        .all()
    )
    created = 0
    for version in versions:
        if version.id in linked:
            continue
        if register_version(db, version) is not None:
            created += 1
    return created
