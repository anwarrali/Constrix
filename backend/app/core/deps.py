import uuid
from typing import Callable, Iterable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.core.security import decode_token
from app.db.database import get_db
from app.models.enums import UserStatus
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.models.revoked_token import RevokedToken
from app.core.security import hash_token

MAIN_CONTRACTOR_AFFILIATION = "main_contractor"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if db.query(RevokedToken).filter(RevokedToken.token_hash == hash_token(token)).first():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        raise credentials_exception

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception

    try:
        user_uuid = uuid.UUID(user_id_str)
    except ValueError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_uuid).first()
    if user is None:
        raise credentials_exception

    if user.status in {UserStatus.INACTIVE, UserStatus.SUSPENDED}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated or suspended",
        )

    if user.must_change_password:
        path = request.url.path.rstrip("/")
        method = request.method.upper()
        allowed_requests = (
            ("GET", "/auth/me"),
            ("GET", "/users/profile"),
            ("PUT", "/users/change-password"),
            ("POST", "/auth/logout"),
        )
        if not any(
            method == allowed_method and path.endswith(allowed_path)
            for allowed_method, allowed_path in allowed_requests
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="PASSWORD_CHANGE_REQUIRED",
            )

    return user


def require_active_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active. Contact your administrator.",
        )
    return current_user


def user_has_project_access(
    db: Session,
    user: User,
    project_id: uuid.UUID,
    *,
    require_management: bool = False,
) -> bool:
    from app.services.authorization import can_work_in_all_projects_effective
    if can_work_in_all_projects_effective(db, user):
        return True

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return False

    if user.id == project.owner_id:
        return True

    if user.id == project.project_manager_id:
        return True

    membership = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user.id,
            ProjectMember.is_active == True,
        )
        .first()
    )
    if membership:
        if require_management:
            from app.services.authorization import has_permission
            return (
                user.id == project.project_manager_id
                or has_permission(db, user, "project.manage_members", project_id)
            )
        return True

    return False

def user_can_see_project_record(db: Session, user: User, project_id: uuid.UUID) -> bool:
    from app.services.authorization import can_view_all_projects_effective
    if can_view_all_projects_effective(db, user):
        return db.query(Project.id).filter(Project.id == project_id).first() is not None
    return user_has_project_access(db, user, project_id)


def accessible_project_ids(db: Session, user: User) -> list[uuid.UUID] | None:
    from app.services.authorization import can_work_in_all_projects_effective
    if can_work_in_all_projects_effective(db, user):
        return None
    member_ids = db.query(ProjectMember.project_id).filter(
        ProjectMember.user_id == user.id, ProjectMember.is_active == True
    )
    return [project_id for (project_id,) in db.query(Project.id).filter(or_(
        Project.id.in_(member_ids), Project.owner_id == user.id, Project.project_manager_id == user.id,
    )).all()]


def get_project_or_403(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if not user_can_see_project_record(db, current_user, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this project")
    return project
