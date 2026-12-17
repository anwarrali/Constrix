from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from typing import List, Optional
import uuid

from app.db.database import get_db
from app.services.authorization import has_permission, require
from app.models.user import User
from app.models.document import Document
from app.schemas.document import DocumentOut
from app.core.deps import get_current_user
from app.core.deps import user_has_project_access, accessible_project_ids
from app.services.document_access import (
    assert_document_readable, readable_document_ids, readable_document_ids_across,
    readable_documents_query,
)
from app.api.downloads import stored_file_response
from app.services.file_storage import delete_upload
from app.services.private_storage import private_storage
from app.models.enums import DocumentType, TaskStatus, NotificationType
from app.models.project import Project
from app.models.rbac import DocumentPartyShare, ProjectParty
from app.models.task import Task
from app.schemas.user import CamelModel
from pydantic import Field
from app.models.notification import Notification
from app.services.audit_service import record_audit
from app.services.rag import ingestion as rag_ingestion
from app.services.file_intelligence import (
    Classification, classify_document, identify_format, text_sample,
)
from pathlib import Path

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("", response_model=List[DocumentOut])
def list_documents(
    project_id: Optional[uuid.UUID] = None,
    document_type: Optional[DocumentType] = None,
    task_id: Optional[uuid.UUID] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if project_id and not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    if project_id:
        query = readable_documents_query(db, current_user, project_id)
    else:
        accessible_ids = accessible_project_ids(db, current_user)
        if accessible_ids is None:
            accessible_ids = [row[0] for row in db.query(Project.id).all()]
        readable_ids = readable_document_ids_across(db, current_user, accessible_ids)
        query = db.query(Document).filter(Document.id.in_(readable_ids))
    if document_type:
        query = query.filter(Document.document_type == document_type)
    if task_id:
        query = query.filter(Document.task_id == task_id)
    if search:
        query = query.filter(Document.title.ilike(f"%{search.strip()}%"))
    return query.all()

@router.get("/project/{project_id}", response_model=List[DocumentOut])
def get_documents_by_project(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    return readable_documents_query(db, current_user, project_id).all()

@router.get("/search", response_model=List[DocumentOut])
def search_documents(
    query: str,
    project_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if project_id:
        if not user_has_project_access(db, current_user, project_id):
            raise HTTPException(status_code=403, detail="You do not have access to this project")
        readable_ids = readable_document_ids(db, current_user, project_id)
    else:
        accessible_ids = accessible_project_ids(db, current_user)
        if accessible_ids is None:
            accessible_ids = [row[0] for row in db.query(Project.id).all()]
        readable_ids = readable_document_ids_across(db, current_user, accessible_ids)
    return (
        db.query(Document)
        .filter(
            Document.id.in_(readable_ids),
            Document.title.ilike(f"%{query}%") | Document.notes.ilike(f"%{query}%"),
        )
        .all()
    )

@router.get("/{document_id}", response_model=DocumentOut)
def get_document_by_id(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    assert_document_readable(db, current_user, doc)
    return doc

def _classify_upload(path: "Path", filename: str, declared: DocumentType) -> Classification | None:
    try:
        with path.open("rb") as handle:
            head = handle.read(1024 * 1024)
        detected = identify_format(head, path.suffix.lower())
        return classify_document(
            filename=filename, content=head, extension=path.suffix.lower(),
            text_sample=text_sample(path, detected),
            declared_type=declared.name,
        )
    except Exception:
        logger.exception("[FileIntelligence] classification failed for %s", path)
        return None


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    project_id: str = Form(...),
    title: str = Form(...),
    document_type: Optional[str] = Form(None),
    task_id: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        proj_uuid = uuid.UUID(project_id)
        task_uuid = uuid.UUID(task_id) if task_id else None
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid projectId or taskId")
    require(db, current_user, "document.upload", proj_uuid)

    if not user_has_project_access(db, current_user, proj_uuid):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    task = db.query(Task).filter(Task.id == task_uuid, Task.project_id == proj_uuid).first() if task_uuid else None
    if task_uuid and not task:
        raise HTTPException(status_code=400, detail="taskId must belong to the selected project")
    if task and not has_permission(db, current_user, "task.edit", proj_uuid) and not any(
        assignee.id == current_user.id for assignee in task.assignees
    ):
        raise HTTPException(status_code=403, detail="You can only attach documents to a task assigned to you")
    storage_key, file_size = await private_storage.save(file, "documents")
    try:
        doc_type = DocumentType((document_type or "other").lower())
    except ValueError:
        private_storage.delete(storage_key)
        raise HTTPException(status_code=400, detail="Unsupported documentType")

    with private_storage.local_path(storage_key) as stored_path:
        classification = _classify_upload(stored_path, file.filename or title, doc_type)

    new_doc = Document(
        project_id=proj_uuid,
        task_id=task_uuid,
        uploaded_by_id=current_user.id,
        title=title,
        document_type=doc_type,
        storage_key=storage_key,
        file_url=f"private://{storage_key}",
        file_size_bytes=file_size,
        mime_type=file.content_type,
        version=1,
        notes=notes,
        detected_format=classification.detected_format if classification else None,
        suggested_document_type=classification.document_type if classification else None,
        classification_json=classification.as_json() if classification else {},
    )
    
    db.add(new_doc)
    db.flush()
    project = db.get(Project, proj_uuid)
    recipients = {project.project_manager_id if project else None}
    if task:
        recipients.update(task.assignee_ids)
    for recipient in recipients - {None, current_user.id}:
        db.add(Notification(
            user_id=recipient,
            title="Document uploaded",
            message=f"{title} was uploaded to {project.name if project else 'the project'}.",
            type=NotificationType.SYSTEM,
            project_id=proj_uuid,
            task_id=task_uuid,
            related_entity_type="DOCUMENT",
            related_entity_id=new_doc.id,
        ))
    record_audit(db, actor_id=current_user.id, action="document_uploaded", entity_type="task" if task_uuid else "document",
                 entity_id=task_uuid or new_doc.id, project_id=proj_uuid,
                 details={"document_id": new_doc.id, "title": title})
    from app.services.domain_event_dispatcher import emit_domain_event
    emit_domain_event(
        db, project_id=proj_uuid, event_type="DOCUMENT_UPLOADED",
        entity_type="DOCUMENT", entity_id=new_doc.id, actor_user_id=current_user.id,
        payload={
            "documentType": new_doc.document_type.value,
            "detectedFormat": new_doc.detected_format,
            "taskId": str(task_uuid) if task_uuid else None,
        },
        correlation_id=f"document:{new_doc.id}",
        idempotency_key=f"DOCUMENT_UPLOADED:{new_doc.id}",
    )
    if rag_ingestion.should_auto_index_document(new_doc):
        rag_ingestion.submit_document_index(db, new_doc)
    db.commit()
    db.refresh(new_doc)
    return new_doc

@router.delete("/{document_id}")
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    project = db.get(Project, doc.project_id)
    if not (
        current_user.id == doc.uploaded_by_id
        or (project and project.project_manager_id == current_user.id)
        or has_permission(db, current_user, "project.edit", doc.project_id)
    ):
        raise HTTPException(status_code=403, detail="You cannot delete this document")
    if doc.task_id and not has_permission(db, current_user, "task.edit", doc.project_id):
        task = db.get(Task, doc.task_id)
        if not task or not any(assignee.id == current_user.id for assignee in task.assignees):
            raise HTTPException(status_code=403, detail="This document is outside your assigned work")
        if task.status in {TaskStatus.UNDER_REVIEW, TaskStatus.DONE}:
            raise HTTPException(status_code=403, detail="Submitted task evidence cannot be deleted")
    record_audit(db, actor_id=current_user.id, action="document_deleted", entity_type="document",
                 entity_id=doc.id, project_id=doc.project_id)
    if doc.storage_key:
        private_storage.delete(doc.storage_key)
    else:
        delete_upload(doc.file_url)
    db.delete(doc)
    db.commit()
    return {"message": "Document deleted successfully"}


SHARE = "document.share_external"


class PartyShareCreate(CamelModel):
    party_id: uuid.UUID
    note: Optional[str] = Field(default=None, max_length=500)


def _shareable_document(db: Session, user: User, document_id: uuid.UUID) -> Document:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    assert_document_readable(db, user, doc)
    require(db, user, SHARE, doc.project_id)
    return doc


def _share_payload(db: Session, share: DocumentPartyShare) -> dict:
    party = db.get(ProjectParty, share.party_id)
    return {"documentId": share.document_id, "partyId": share.party_id,
            "partyName": party.display_name if party else None,
            "partyKind": party.kind if party else None,
            "sharedById": share.shared_by_id, "note": share.note,
            "createdAt": share.created_at}


@router.get("/{document_id}/party-shares")
def list_party_shares(document_id: uuid.UUID, db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    doc = _shareable_document(db, current_user, document_id)
    rows = db.query(DocumentPartyShare).filter(DocumentPartyShare.document_id == doc.id).all()
    return [_share_payload(db, row) for row in rows]


@router.post("/{document_id}/party-shares", status_code=201)
def share_with_party(document_id: uuid.UUID, data: PartyShareCreate, db: Session = Depends(get_db),
                     current_user: User = Depends(get_current_user)):
    doc = _shareable_document(db, current_user, document_id)
    party = db.get(ProjectParty, data.party_id)
    if party is None or party.project_id != doc.project_id or not party.is_active:
        raise HTTPException(status_code=400, detail="That party is not active on this document's project")
    existing = db.query(DocumentPartyShare).filter(
        DocumentPartyShare.document_id == doc.id, DocumentPartyShare.party_id == party.id).first()
    if existing:
        raise HTTPException(status_code=409, detail="This document is already shared with that party")
    share = DocumentPartyShare(document_id=doc.id, party_id=party.id,
                               shared_by_id=current_user.id, note=data.note)
    db.add(share)
    record_audit(db, actor_id=current_user.id, action="document_shared_with_party", entity_type="document",
                 entity_id=doc.id, project_id=doc.project_id,
                 details={"partyId": str(party.id), "partyKind": party.kind})
    db.commit()
    db.refresh(share)
    return _share_payload(db, share)


@router.delete("/{document_id}/party-shares/{party_id}")
def unshare_with_party(document_id: uuid.UUID, party_id: uuid.UUID, db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    doc = _shareable_document(db, current_user, document_id)
    share = db.query(DocumentPartyShare).filter(
        DocumentPartyShare.document_id == doc.id, DocumentPartyShare.party_id == party_id).first()
    if not share:
        raise HTTPException(status_code=404, detail="This document is not shared with that party")
    db.delete(share)
    record_audit(db, actor_id=current_user.id, action="document_unshared_with_party", entity_type="document",
                 entity_id=doc.id, project_id=doc.project_id, details={"partyId": str(party_id)})
    db.commit()
    return {"message": "Share removed"}

@router.get("/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    assert_document_readable(db, current_user, doc)
    if not doc.storage_key:
        raise HTTPException(
            status_code=409,
            detail="This document predates secure storage and has not been migrated yet",
        )
    if not private_storage.exists(doc.storage_key):
        raise HTTPException(status_code=404, detail="Stored file is unavailable")
    return stored_file_response(
        doc.storage_key,
        filename=doc.title or "document",
        media_type=doc.mime_type or "application/octet-stream",
    )
