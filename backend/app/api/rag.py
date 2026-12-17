import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, user_has_project_access
from app.db.database import get_db
from app.models.document import Document
from app.models.ingestion import IngestedFile
from app.models.user import User
from app.schemas.rag import (
    DocumentIndexStatus,
    FileSearchHit,
    FileSearchRequest,
    FileSearchResponse,
    FileSearchSnippet,
    IngestedFileIndexStatus,
    RagCitation,
    RagQueryRequest,
    RagQueryResponse,
    RagReindexRequest,
    RagReindexStatus,
)
from app.services import rag
from app.services.audit_service import record_audit
from app.services.document_access import (
    assert_document_readable,
    assert_ingested_file_readable,
    readable_document_ids,
    readable_ingested_file_ids,
)
from app.services.authorization import require
from app.services.rag import maintenance, text_source
from app.services.rag.answering import AnswerError, AnswerService
from app.services.rag.embeddings import EmbeddingError, EmbeddingService
from app.services.rag.pdf_text import DocumentTextError
from app.services.rag.xlsx_analysis import SpreadsheetAnalysisError, answer_workbook
from app.services.private_storage import private_storage
from app.models.ifc import IFCModelVersion
from app.models.site_report import SiteReport
from app.services.knowledge_router import SourceAvailability, route_question

router = APIRouter(prefix="/rag", tags=["RAG"])

CONFLICT_REVIEW_TOP_K = 20
_CONFLICT_REVIEW = re.compile(
    r"\b(?:conflicts?|conflicting|discrepancy|discrepancies|differences?|compare|comparison|contrast)\b|"
    r"(?:تعارضات?|اختلافات?|تناقضات?|فروقات|قارن|مقارنة)",
    re.IGNORECASE,
)


def _retrieval_limit(query: str) -> int | None:
    return max(settings.RAG_TOP_K, CONFLICT_REVIEW_TOP_K) if _CONFLICT_REVIEW.search(query) else None


def _require_enabled() -> None:
    if not settings.RAG_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document question answering is not enabled on this server",
        )


def _get_readable_document(
    document_id: uuid.UUID, db: Session, current_user: User
) -> Document:
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    assert_document_readable(db, current_user, document)
    return document


def _get_readable_ingested_file(
    file_id: uuid.UUID, db: Session, current_user: User
) -> IngestedFile:
    file = db.query(IngestedFile).filter(IngestedFile.id == file_id).first()
    if not file:
        raise HTTPException(status_code=404, detail="File not found")
    assert_ingested_file_readable(db, current_user, file)
    return file


def _ingested_file_status(db: Session, file: IngestedFile) -> IngestedFileIndexStatus:
    indexable = text_source.is_indexable(file)
    return IngestedFileIndexStatus(
        file_id=file.id,
        status=file.index_status or rag.STATUS_NOT_INDEXED,
        extraction=text_source.extraction_kind(file),
        indexable=indexable,
        not_indexable_reason=None if indexable else text_source.why_not_indexable(file),
        chunk_count=rag.ingested_file_chunk_count(db, file.id),
        indexed_at=file.indexed_at,
        error=file.index_error,
    )


@router.post(
    "/files/{file_id}/index",
    response_model=IngestedFileIndexStatus,
    status_code=status.HTTP_202_ACCEPTED,
)
def index_ingested_file(
    file_id: uuid.UUID,
    force: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    file = _get_readable_ingested_file(file_id, db, current_user)

    if not text_source.is_indexable(file):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=text_source.why_not_indexable(file),
        )
    if file.index_status == rag.STATUS_INDEXING and not force:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This file is already being indexed. If a previous run was "
                "interrupted, retry with force=true."
            ),
        )

    rag.submit_ingested_file_index(db, file, force=force)
    db.commit()
    return _ingested_file_status(db, file)


@router.get("/files/{file_id}/status", response_model=IngestedFileIndexStatus)
def ingested_file_index_status(
    file_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    file = _get_readable_ingested_file(file_id, db, current_user)
    return _ingested_file_status(db, file)


@router.post(
    "/documents/{document_id}/index",
    response_model=DocumentIndexStatus,
    status_code=status.HTTP_202_ACCEPTED,
)
def index_document(
    document_id: uuid.UUID,
    force: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    document = _get_readable_document(document_id, db, current_user)

    try:
        result = rag.index_document(db, document, force=force)
    except rag.IndexingInProgress as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    except rag.IndexingFailed as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))

    return DocumentIndexStatus(
        document_id=result.document_id,
        status=result.status,
        page_count=result.page_count,
        chunk_count=result.chunk_count,
        indexed_at=result.indexed_at,
        error=None,
    )


@router.get("/documents/{document_id}/status", response_model=DocumentIndexStatus)
def document_index_status(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    document = _get_readable_document(document_id, db, current_user)

    return DocumentIndexStatus(
        document_id=document.id,
        status=document.index_status or rag.STATUS_NOT_INDEXED,
        page_count=document.page_count,
        chunk_count=rag.chunk_count(db, document.id),
        indexed_at=document.indexed_at,
        error=document.index_error,
    )


@router.post("/query", response_model=RagQueryResponse)
def query_documents(
    payload: RagQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()

    if not user_has_project_access(db, current_user, payload.project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")

    if payload.document_id:
        document = _get_readable_document(payload.document_id, db, current_user)
        if document.project_id != payload.project_id:
            raise HTTPException(
                status_code=400, detail="documentId does not belong to the selected project"
            )
        if document.index_status != rag.STATUS_READY:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This document is not indexed yet",
            )
        allowed_ids = [document.id]
        allowed_file_ids: list = []
        routing = None

        if document.detected_format == "XLSX" and document.storage_key:
            try:
                with private_storage.local_path(document.storage_key) as path:
                    structured = answer_workbook(path, payload.query)
            except (DocumentTextError, SpreadsheetAnalysisError) as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"The workbook could not be analyzed safely: {error}",
                ) from error
            if structured is not None:
                return RagQueryResponse(
                    answer=structured.answer,
                    found=bool(structured.evidence),
                    verified=bool(structured.evidence),
                    outcome=structured.outcome,
                    citations=[
                        RagCitation(
                            source_type="DOCUMENT",
                            document_id=document.id,
                            title=document.title,
                            page=item.page,
                            snippet=item.snippet,
                            sheet=item.sheet,
                            cell_range=item.cell_range,
                        )
                        for item in structured.evidence
                    ],
                    chunks_used=0,
                    route="DOCUMENTS",
                    route_reason="A deterministic spreadsheet operation answered the scoped question.",
                )
    else:
        routing = route_question(
            payload.query,
            availability=_availability(db, payload.project_id),
        )
        if not routing.needs_document_retrieval:
            return RagQueryResponse(
                answer=(
                    f"{routing.reason} Ask this through the project knowledge endpoint, "
                    "which reads that source directly."
                ),
                found=False, citations=[], chunks_used=0,
                route=routing.source.value, route_reason=routing.reason,
                route_matched=routing.matched,
            )
        readable = readable_document_ids(db, current_user, payload.project_id)
        allowed_ids = [
            row[0]
            for row in db.query(Document.id)
            .filter(
                Document.id.in_(readable),
                Document.index_status == rag.STATUS_READY,
            )
            .all()
        ] if readable else []
        readable_files = readable_ingested_file_ids(db, current_user, payload.project_id)
        allowed_file_ids = [
            row[0]
            for row in db.query(IngestedFile.id)
            .filter(
                IngestedFile.id.in_(readable_files),
                IngestedFile.index_status == rag.STATUS_READY,
            )
            .all()
        ] if readable_files else []

    try:
        retrieved = rag.retrieve(
            db,
            project_id=payload.project_id,
            readable_document_ids=allowed_ids,
            readable_ingested_file_ids=allowed_file_ids,
            query=payload.query,
            k=_retrieval_limit(payload.query),
            embedding_service=EmbeddingService(),
        )
        answer = AnswerService().answer(payload.query, retrieved)
        from app.services.insight_access import require_readable_chunks
        require_readable_chunks(db,current_user,payload.project_id,retrieved)
    except EmbeddingError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error))
    except AnswerError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error))

    return RagQueryResponse(
        answer=answer.answer,
        found=answer.found,
        verified=answer.verified,
        outcome=answer.outcome,
        citations=[
            RagCitation(
                source_type=citation.source_type,
                document_id=citation.document_id,
                ingested_file_id=citation.ingested_file_id,
                title=citation.title,
                page=citation.page,
                snippet=citation.snippet,
                sheet=citation.sheet,
                cell_range=citation.cell_range,
            )
            for citation in answer.citations
        ],
        chunks_used=answer.chunks_used,
        route=routing.source.value if routing else "DOCUMENTS",
        route_reason=routing.reason if routing else "A specific document was named by the caller.",
        route_matched=routing.matched if routing else None,
    )


@router.post("/search", response_model=FileSearchResponse)
def search_files(
    payload: FileSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import time

    from app.services.rag.search import search_project_files

    started = time.monotonic()
    if not user_has_project_access(db, current_user, payload.project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")

    outcome = search_project_files(
        db,
        project_id=payload.project_id,
        readable_document_ids=list(readable_document_ids(db, current_user, payload.project_id) or []),
        readable_ingested_file_ids=list(
            readable_ingested_file_ids(db, current_user, payload.project_id) or []
        ),
        query=payload.query,
        embedding_service=EmbeddingService() if settings.RAG_ENABLED else _NoEmbeddings(),
    )
    return FileSearchResponse(
        query=payload.query,
        semantic=outcome.semantic_used,
        took_ms=int((time.monotonic() - started) * 1000),
        results=[
            FileSearchHit(
                source_type=hit.source_type,
                document_id=hit.source_id if hit.source_type == "DOCUMENT" else None,
                ingested_file_id=hit.source_id if hit.source_type == "INGESTED_FILE" else None,
                title=hit.title,
                format=hit.format,
                document_type=hit.document_type,
                score=hit.score,
                matched_terms=sorted(hit.matched_terms),
                title_match=hit.title_match,
                semantic=hit.semantic,
                snippets=[FileSearchSnippet(page=s.page, snippet=s.snippet) for s in hit.snippets],
            )
            for hit in outcome.hits
        ],
    )


class _NoEmbeddings:
    def embed_one(self, _text: str):
        raise EmbeddingError("RAG is disabled on this server")


def _reindex_status(db: Session, project_id, job) -> RagReindexStatus:
    summary = maintenance.project_reembedding_summary(db, project_id)
    if job is None:
        return RagReindexStatus(project_id=project_id, embedding_summary=summary)
    return RagReindexStatus(
        job_id=job.id,
        project_id=project_id,
        status=job.status,
        scope=job.scope,
        attempt=job.attempt,
        total_sources=job.total_sources,
        processed_sources=job.processed_sources,
        succeeded_sources=job.succeeded_sources,
        failed_sources=job.failed_sources,
        skipped_sources=job.skipped_sources,
        chunk_count=job.chunk_count,
        embedding_model=job.embedding_model,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_ms=job.duration_ms,
        failure_code=job.failure_code,
        embedding_summary=summary,
    )


def _assert_may_reindex(db: Session, project_id, current_user: User) -> None:
    if not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    require(db, current_user, "document.upload", project_id)


@router.post(
    "/projects/{project_id}/reindex",
    response_model=RagReindexStatus,
    status_code=status.HTTP_202_ACCEPTED,
)
def reindex_project(
    project_id: uuid.UUID,
    payload: RagReindexRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    _assert_may_reindex(db, project_id, current_user)

    scope = (payload.scope if payload else None) or maintenance.SCOPE_STALE
    try:
        job = maintenance.request_project_reindex(
            db, project_id=project_id, requested_by_id=current_user.id, scope=scope,
        )
    except maintenance.ReindexRefused as refusal:
        code = (
            status.HTTP_409_CONFLICT
            if refusal.code == maintenance.ERROR_ALREADY_RUNNING
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=code, detail={"code": refusal.code, "message": refusal.detail},
        )

    record_audit(
        db, actor_id=current_user.id, action="rag_project_reindex_requested",
        entity_type="project", entity_id=project_id, project_id=project_id,
        details={"scope": scope, "sources": job.total_sources},
    )
    maintenance.submit_project_reindex(db, job)
    db.commit()
    db.refresh(job)
    return _reindex_status(db, project_id, job)


@router.get("/projects/{project_id}/reindex", response_model=RagReindexStatus)
def project_reindex_status(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_enabled()
    if not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    require(db, current_user, "document.view", project_id)
    return _reindex_status(db, project_id, maintenance.latest_job(db, project_id))


def _availability(db: Session, project_id) -> SourceAvailability:
    return SourceAvailability(
        documents=True,
        ifc=db.query(IFCModelVersion.id).filter(
            IFCModelVersion.project_id == project_id,
            IFCModelVersion.processing_status.in_(["READY", "READY_WITH_WARNINGS"]),
        ).first() is not None,
        site_reports=db.query(SiteReport.id).filter(
            SiteReport.project_id == project_id
        ).first() is not None,
        structured=True,
    )
