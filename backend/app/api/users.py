from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from typing import List, Optional
import uuid
from datetime import datetime, timezone

from app.db.database import get_db
from app.models.user import User, EngineerProfile
from app.models.project import Project, ProjectMember
from app.models.task import Task, TaskComment, task_assignees
from app.models.issue import Issue
from app.models.document import Document, MediaAsset
from app.models.site_report import SiteReport, SiteReportTemplate
from app.models.design_change import DesignChange
from app.models.message import Conversation, Message
from app.models.attachment import Attachment
from app.models.cost_validation import CostValidation
from app.models.voice_recording import VoiceRecording
from app.models.field_submission import FieldSubmission
from app.models.ifc import IFCComparison, IFCModelGroup, IFCModelVersion
from app.models.ingestion import IngestedFile
from app.models.rag_job import RagIndexJob
from app.models.collaboration import OwnerRequest, SiteVisit
from app.models.voice_analysis import VoiceAnalysis
from app.models.voice_action import VoiceExecutionLog
from app.models.ai_governance import AIActionVersion
from app.models.enums import UserStatus, EngineerDiscipline
from app.schemas.user import (
    UserOut,
    UserUpdate,
    UserAdminUpdate,
    ChangePasswordRequest,
    UserCreateByAdmin,
    UserCreateResponse,
)
from app.core.deps import get_current_user
from app.models.rbac import Discipline, Role
from app.services import rbac
from app.services.authorization import (
    can_be_project_client, can_run_project, has_permission, require, require_permission,
)
from app.core.security import hash_password, verify_password
from app.services.user_service import create_provisioned_user, generate_temporary_password
from app.services.file_storage import save_upload
from app.services.audit_service import record_audit
from app.services.step_up_service import require_step_up
from app.models.notification import Notification
from app.models.password_reset import PasswordResetToken
from app.models.enums import NotificationType
from sqlalchemy import or_

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=List[UserOut])
def list_users(
    role_id: Optional[uuid.UUID] = None,
    status: Optional[UserStatus] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    query = db.query(User)
    if current_user.company_id:
        query = query.filter(User.company_id == current_user.company_id)

    if role_id:
        query = query.filter(User.org_role_id == role_id)
    if status:
        query = query.filter(User.status == status)
    if search:
        query = query.filter(User.full_name.ilike(f"%{search}%") | User.email.ilike(f"%{search}%"))
    return query.order_by(User.full_name).all()


@router.get("/search", response_model=List[UserOut])
def search_users(
    q: str,
    role_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not (
        has_permission(db, current_user, "project.manage_members")
        or has_permission(db, current_user, "platform.manage_users")
    ):
        raise HTTPException(status_code=403, detail="Not authorized to search users")

    query = db.query(User).filter(
        User.status == UserStatus.ACTIVE,
        User.full_name.ilike(f"%{q}%") | User.email.ilike(f"%{q}%"),
    )
    if current_user.company_id:
        query = query.filter(User.company_id == current_user.company_id)
    if role_id:
        query = query.filter(User.org_role_id == role_id)
    else:
        query = query.filter(rbac.staffable_filter(db))

    return query.limit(20).all()


@router.get("/eligible", response_model=List[UserOut])
def eligible_users(
    purpose: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not (
        has_permission(db, current_user, "platform.create_project")
        or has_permission(db, current_user, "project.edit")
        or has_permission(db, current_user, "project.manage_members")
    ):
        raise HTTPException(status_code=403, detail="Not authorized to list project principals")
    rules = {"project_owner": can_be_project_client, "project_manager": can_run_project}
    rule = rules.get(purpose)
    if rule is None:
        raise HTTPException(status_code=400, detail="purpose must be project_owner or project_manager")
    query = db.query(User).filter(User.status == UserStatus.ACTIVE)
    if current_user.company_id:
        query = query.filter(User.company_id == current_user.company_id)
    return [user for user in query.order_by(User.full_name).all() if rule(db, user)]


def _requested_org_role(db: Session, role_id: uuid.UUID) -> Role:
    office = rbac.ensure_tenant_organization(db)
    role = db.get(Role, role_id)
    if role is None or not role.is_active:
        raise HTTPException(status_code=400, detail="That office role does not exist")
    if role.organization_id is not None and role.organization_id != office.id:
        raise HTTPException(status_code=400, detail="That role belongs to another office")
    if role.is_archived:
        raise HTTPException(
            status_code=400,
            detail=f"Accounts cannot be created under the '{role.name_en}' role",
        )
    return role


def _requested_disciplines(db: Session, discipline_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    if not discipline_ids:
        return []
    office = rbac.ensure_tenant_organization(db)
    found = {
        row.id for row in db.query(Discipline).filter(
            Discipline.id.in_(discipline_ids),
            Discipline.is_active.is_(True),
            or_(
                Discipline.organization_id.is_(None),
                Discipline.organization_id == office.id,
            ),
        ).all()
    }
    missing = [str(item) for item in discipline_ids if item not in found]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown or inactive discipline: {', '.join(missing)}",
        )
    return list(discipline_ids)


@router.post("", response_model=UserCreateResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user_data: UserCreateByAdmin,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require(db, current_user, "platform.manage_users")

    org_role = _requested_org_role(db, user_data.org_role_id)
    discipline_ids = _requested_disciplines(db, user_data.discipline_ids)

    discipline = None
    employee_id = None
    if user_data.engineer_profile:
        discipline = user_data.engineer_profile.discipline
        employee_id = user_data.engineer_profile.employee_id

    try:
        user, _ = create_provisioned_user(
            db,
            creator=current_user,
            email=user_data.email,
            full_name=user_data.full_name,
            org_role=org_role,
            discipline_ids=discipline_ids,
            phone_number=user_data.phone_number,
            organization=user_data.organization,
            engineer_discipline=discipline,
            employee_id=employee_id,
            password=user_data.password,
            send_email=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response = UserCreateResponse.model_validate(user)
    record_audit(db, actor_id=current_user.id, action="created", entity_type="user", entity_id=user.id,
                 details={"org_role": org_role.code,
                          "disciplines": [str(item) for item in discipline_ids],
                          "direct_account": True})
    db.commit()
    return response


@router.get("/profile", response_model=UserOut)
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/profile", response_model=UserOut)
def update_profile(
    update_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if update_data.email is not None:
        existing = db.query(User).filter(User.email == update_data.email, User.id != current_user.id).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")
        current_user.email = update_data.email

    if update_data.full_name is not None:
        current_user.full_name = update_data.full_name
    if update_data.phone_number is not None:
        current_user.phone_number = update_data.phone_number
    if update_data.avatar_url is not None:
        current_user.avatar_url = update_data.avatar_url
    if update_data.telegram_chat_id is not None:
        current_user.telegram_chat_id = update_data.telegram_chat_id
    if update_data.notify_by_email is not None:
        current_user.notify_by_email = update_data.notify_by_email
    if update_data.notify_by_telegram is not None:
        current_user.notify_by_telegram = update_data.notify_by_telegram

    if update_data.engineer_profile and current_user.engineer_profile:
        ep = current_user.engineer_profile
        ep.discipline = update_data.engineer_profile.discipline
        ep.license_number = update_data.engineer_profile.license_number
        ep.years_of_experience = update_data.engineer_profile.years_of_experience
        ep.can_act_as_project_manager = update_data.engineer_profile.can_act_as_project_manager
    elif update_data.engineer_profile:
        ep = EngineerProfile(
            user_id=current_user.id,
            discipline=update_data.engineer_profile.discipline,
            license_number=update_data.engineer_profile.license_number,
            years_of_experience=update_data.engineer_profile.years_of_experience,
            can_act_as_project_manager=update_data.engineer_profile.can_act_as_project_manager,
        )
        db.add(ep)

    db.commit()
    db.refresh(current_user)
    return current_user


@router.put("/change-password")
def change_password(
    data: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(data.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect current password")

    forced_first_change = current_user.must_change_password
    if not forced_first_change:
        require_step_up(db, current_user, "security.change_password")

    current_user.hashed_password = hash_password(data.new_password)
    current_user.must_change_password = False
    if not current_user.invitation_accepted:
        current_user.invitation_accepted = True
    if current_user.status == UserStatus.PENDING:
        current_user.status = UserStatus.ACTIVE
    record_audit(db, actor_id=current_user.id, action="password_changed",
                 entity_type="user", entity_id=current_user.id,
                 details={"stepUp": not forced_first_change,
                          "forcedFirstChange": forced_first_change})
    db.commit()
    return {"message": "Password updated successfully"}


@router.post("/avatar")
async def upload_avatar(
    avatar: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    avatar_url, _ = await save_upload(avatar, "avatars")
    current_user.avatar_url = avatar_url
    db.commit()
    return {"avatarUrl": avatar_url}


@router.get("/{user_id}", response_model=UserOut)
def get_user_by_id(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not has_permission(db, current_user, "platform.manage_users") and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to view this user")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if current_user.company_id and user.company_id != current_user.company_id:
        raise HTTPException(status_code=403, detail="Not authorized to view this user")
    return user


@router.put("/{user_id}", response_model=UserOut)
def update_user_by_admin(
    user_id: uuid.UUID,
    update_data: UserAdminUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        if current_user.company_id and user.company_id != current_user.company_id:
            raise HTTPException(status_code=403, detail="Not authorized to update this user")

        if update_data.email is not None:
            normalized_email = update_data.email.lower().strip()
            existing = db.query(User).filter(User.email == normalized_email, User.id != user.id).first()
            if existing:
                raise HTTPException(status_code=400, detail="Email already in use")
            user.email = normalized_email
        if update_data.full_name is not None:
            user.full_name = update_data.full_name.strip()
        if update_data.phone_number is not None:
            user.phone_number = update_data.phone_number
        if update_data.organization is not None:
            user.organization = update_data.organization
        if update_data.status is not None:
            if user.id == current_user.id and update_data.status != UserStatus.ACTIVE:
                raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
            user.status = update_data.status

        if update_data.org_role_id is not None and update_data.org_role_id != user.org_role_id:
            org_role = _requested_org_role(db, update_data.org_role_id)
            require_step_up(db, current_user, "admin.change_user_role")
            if user.id == current_user.id and not org_role.undeletable:
                raise HTTPException(
                    status_code=400,
                    detail="You cannot move yourself off the administrator role",
                )
            rbac.assign_org_role(
                db, user=user, role=org_role,
                organization_id=user.company_id or rbac.ensure_tenant_organization(db).id,
            )
        if update_data.discipline_ids is not None:
            wanted = _requested_disciplines(db, update_data.discipline_ids)
            rbac.set_user_disciplines(
                db, user=user, discipline_ids=wanted,
                primary_id=wanted[0] if wanted else None,
            )

        if update_data.engineer_profile:
            if user.engineer_profile:
                user.engineer_profile.discipline = update_data.engineer_profile.discipline
                user.engineer_profile.license_number = update_data.engineer_profile.license_number
                user.engineer_profile.years_of_experience = update_data.engineer_profile.years_of_experience
                user.engineer_profile.employee_id = update_data.engineer_profile.employee_id
                user.engineer_profile.can_act_as_project_manager = False
            else:
                user.engineer_profile = EngineerProfile(
                    user_id=user.id,
                    discipline=update_data.engineer_profile.discipline,
                    license_number=update_data.engineer_profile.license_number,
                    years_of_experience=update_data.engineer_profile.years_of_experience,
                    employee_id=update_data.engineer_profile.employee_id,
                    can_act_as_project_manager=False,
                )

        record_audit(db, actor_id=current_user.id, action="updated", entity_type="user", entity_id=user.id,
                     details={"fields": sorted(update_data.model_fields_set),
                              "org_role": user.org_role.code if user.org_role else None})
        db.commit()
        db.refresh(user)
        return user
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="Could not update user. Check role, specialization, and database migrations.") from exc


@router.put("/{user_id}/deactivate")
def deactivate_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    require_step_up(db, current_user, "admin.deactivate_user")
    user.status = UserStatus.INACTIVE
    record_audit(db, actor_id=current_user.id, action="deactivated", entity_type="user", entity_id=user.id)
    db.commit()
    return {"message": "User deactivated successfully"}


@router.put("/{user_id}/activate")
def activate_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.status = UserStatus.ACTIVE
    db.add(Notification(user_id=user.id, title="Account reactivated", message="Your account access was restored by an administrator.", type=NotificationType.SYSTEM))
    record_audit(db, actor_id=current_user.id, action="reactivated", entity_type="user", entity_id=user.id)
    db.commit()
    return {"message": "User activated successfully"}


@router.delete("/{user_id}")
def permanently_delete_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot permanently delete your own administrator account")
    require_step_up(db, current_user, "admin.delete_user")

    detachable_links = {
        "ownedProjects": db.query(Project.id).filter(Project.owner_id == user.id).count(),
        "managedProjects": db.query(Project.id).filter(Project.project_manager_id == user.id).count(),
        "projectMemberships": db.query(ProjectMember.id).filter(ProjectMember.user_id == user.id).count(),
        "taskAssignments": db.query(task_assignees.c.task_id).filter(task_assignees.c.user_id == user.id).count(),
    }
    blockers = {
        "created tasks": db.query(Task.id).filter(Task.created_by_id == user.id).first(),
        "task comments": db.query(TaskComment.id).filter(TaskComment.author_id == user.id).first(),
        "issues": db.query(Issue.id).filter(or_(Issue.raised_by_id == user.id, Issue.assigned_to_id == user.id)).first(),
        "documents or media": db.query(Document.id).filter(Document.uploaded_by_id == user.id).first()
            or db.query(MediaAsset.id).filter(MediaAsset.uploaded_by_id == user.id).first(),
        "site reports": db.query(SiteReport.id).filter(SiteReport.submitted_by_id == user.id).first(),
        "site report templates": db.query(SiteReportTemplate.id).filter(SiteReportTemplate.created_by_id == user.id).first(),
        "design changes": db.query(DesignChange.id).filter(DesignChange.proposed_by_id == user.id).first(),
        "messages": db.query(Message.id).filter(Message.sender_id == user.id).first(),
        "conversations created": db.query(Conversation.id).filter(Conversation.created_by_id == user.id).first(),
        "attachments": db.query(Attachment.id).filter(Attachment.uploaded_by_id == user.id).first(),
        "cost records": db.query(CostValidation.id).filter(CostValidation.requested_by_id == user.id).first(),
        "voice recordings": db.query(VoiceRecording.id).filter(VoiceRecording.recorded_by_id == user.id).first(),
        "field submissions": db.query(FieldSubmission.id).filter(FieldSubmission.submitted_by_id == user.id).first(),
        "IFC model groups": db.query(IFCModelGroup.id).filter(IFCModelGroup.created_by_id == user.id).first(),
        "IFC model versions": db.query(IFCModelVersion.id).filter(IFCModelVersion.uploaded_by_id == user.id).first(),
        "IFC comparisons": db.query(IFCComparison.id).filter(IFCComparison.created_by_id == user.id).first(),
        "client requests": db.query(OwnerRequest.id).filter(OwnerRequest.created_by_id == user.id).first(),
        "site visits": db.query(SiteVisit.id).filter(
            or_(SiteVisit.created_by_id == user.id, SiteVisit.engineer_id == user.id)
        ).first(),
        "voice analyses": db.query(VoiceAnalysis.id).filter(VoiceAnalysis.user_id == user.id).first(),
        "voice execution logs": db.query(VoiceExecutionLog.id).filter(VoiceExecutionLog.actor_user_id == user.id).first(),
        "AI action history": db.query(AIActionVersion.id).filter(AIActionVersion.actor_user_id == user.id).first(),
        "ingested files": db.query(IngestedFile.id).filter(IngestedFile.uploaded_by_id == user.id).first(),
        "RAG re-index runs": db.query(RagIndexJob.id).filter(RagIndexJob.requested_by_id == user.id).first(),
    }
    active_blockers = [label for label, found in blockers.items() if found]
    if active_blockers:
        raise HTTPException(
            status_code=409,
            detail=(
                "This user is linked to project history and cannot be permanently deleted safely. "
                f"Deactivate the account instead. Linked data: {', '.join(active_blockers)}."
            ),
        )

    record_audit(
        db,
        actor_id=current_user.id,
        action="permanently_deleted",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "org_role": user.org_role.code if user.org_role else None,
                 "detachedLinks": detachable_links},
    )
    db.delete(user)
    db.commit()
    return {"message": "User permanently deleted"}

@router.post("/{user_id}/reset-password")
def admin_reset_password(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("platform.manage_users")),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    require_step_up(db, current_user, "admin.reset_user_password")
    temporary_password = generate_temporary_password()
    user.hashed_password = hash_password(temporary_password)
    user.must_change_password = True
    user.invitation_accepted = False
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: datetime.now(timezone.utc)}, synchronize_session=False)
    db.add(Notification(user_id=user.id, title="Password reset by administrator",
                        message="Use the temporary password provided by your administrator. You must change it after signing in.",
                        type=NotificationType.SYSTEM))
    record_audit(db, actor_id=current_user.id, action="password_reset", entity_type="user", entity_id=user.id)
    db.commit()
    return {"temporaryPassword": temporary_password, "mustChangePassword": True}
