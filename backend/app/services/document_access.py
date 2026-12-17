from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.deps import user_has_project_access
from app.models.document import Document
from app.models.enums import DocumentType, TaskStatus
from app.models.ingestion import IngestedFile
from app.models.rbac import DocumentPartyShare
from app.models.task import Task
from app.models.user import User
from app.services import rbac
from app.services.authorization import has_permission


def party_document_scope(query, db: Session, party_id: uuid.UUID, user_id: uuid.UUID):
    shared = db.query(DocumentPartyShare.document_id).filter(
        DocumentPartyShare.party_id == party_id
    ).scalar_subquery()
    return query.filter(or_(
        Document.id.in_(shared),
        Document.uploaded_by_id == user_id,
    ))


def _official_or_approved():
    official = and_(
        Document.task_id.is_(None),
        Document.document_type.in_([DocumentType.CONTRACT, DocumentType.PERMIT]),
    )
    approved_work = Document.task.has(and_(
        Task.status == TaskStatus.DONE,
        Task.review_status == "approved",
    ))
    return official, approved_work


def client_document_scope(query, db: Session, party_id: uuid.UUID | None, user_id: uuid.UUID):
    official, approved_work = _official_or_approved()
    conditions = [official, approved_work]
    if party_id is not None:
        shared = db.query(DocumentPartyShare.document_id).filter(
            DocumentPartyShare.party_id == party_id
        ).scalar_subquery()
        conditions.append(Document.id.in_(shared))
    return query.filter(or_(*conditions))


def discipline_document_scope(
    query, db: Session, current_user: User, project_id: uuid.UUID
):
    disciplines = rbac.disciplines_for_member(db, current_user.id, project_id)
    codes = rbac.discipline_codes(disciplines)
    if not codes:
        return query
    authorized_tasks = db.query(Task.id).filter(
        Task.project_id == project_id,
        Task.discipline.in_(codes),
    ).scalar_subquery()
    return query.filter(or_(
        Document.task_id.is_(None),
        Document.task_id.in_(authorized_tasks),
    ))


def readable_documents_query(db: Session, current_user: User, project_id: uuid.UUID):
    query = db.query(Document).filter(Document.project_id == project_id)

    context = rbac.membership_context(db, current_user.id, project_id)
    if context.is_external:
        if context.party.kind == "CLIENT":
            return client_document_scope(query, db, context.party.id, current_user.id)
        return party_document_scope(query, db, context.party.id, current_user.id)

    if not current_user.is_internal:
        return query.filter(Document.uploaded_by_id == current_user.id)

    if has_permission(db, current_user, "project.view_all_disciplines", project_id):
        return query

    return discipline_document_scope(query, db, current_user, project_id)


def readable_document_ids(db: Session, current_user: User, project_id: uuid.UUID) -> list[uuid.UUID]:
    return [
        row[0] for row in
        readable_documents_query(db, current_user, project_id)
        .with_entities(Document.id).all()
    ]


def readable_document_ids_across(
    db: Session, current_user: User, project_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for project_id in project_ids:
        ids.extend(readable_document_ids(db, current_user, project_id))
    return ids


def assert_document_readable(db: Session, current_user: User, document: Document) -> None:
    if not user_has_project_access(db, current_user, document.project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this document")

    permitted = (
        readable_documents_query(db, current_user, document.project_id)
        .filter(Document.id == document.id)
        .first()
    )
    if permitted is not None:
        return

    context = rbac.membership_context(db, current_user.id, document.project_id)
    if context.is_external and context.party.kind == "CLIENT":
        raise HTTPException(
            status_code=403,
            detail="Clients can access finalized and approved documents only",
        )
    if context.is_external:
        raise HTTPException(
            status_code=403,
            detail="This document has not been shared with your organization",
        )
    raise HTTPException(status_code=403, detail="This document is outside your discipline")


def readable_ingested_files_query(db: Session, current_user: User, project_id: uuid.UUID):
    query = db.query(IngestedFile).filter(IngestedFile.project_id == project_id)

    context = rbac.membership_context(db, current_user.id, project_id)
    if context.is_external:
        return query.filter(IngestedFile.uploaded_by_id == current_user.id)

    if not current_user.is_internal:
        return query.filter(IngestedFile.uploaded_by_id == current_user.id)

    return query


def readable_ingested_file_ids(
    db: Session, current_user: User, project_id: uuid.UUID
) -> list[uuid.UUID]:
    if not user_has_project_access(db, current_user, project_id):
        return []
    if not has_permission(db, current_user, "document.view", project_id):
        return []
    return [
        row[0] for row in
        readable_ingested_files_query(db, current_user, project_id)
        .with_entities(IngestedFile.id).all()
    ]


def assert_ingested_file_readable(
    db: Session, current_user: User, file: IngestedFile
) -> None:
    if not user_has_project_access(db, current_user, file.project_id):
        raise HTTPException(status_code=404, detail="File not found")
    if not has_permission(db, current_user, "document.view", file.project_id):
        raise HTTPException(
            status_code=403, detail="You cannot open this project's files"
        )
    permitted = (
        readable_ingested_files_query(db, current_user, file.project_id)
        .filter(IngestedFile.id == file.id)
        .first()
    )
    if permitted is None:
        raise HTTPException(
            status_code=403,
            detail="This file has not been shared with you",
        )
