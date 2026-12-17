from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import List, Optional
import uuid

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.models.notification import Notification
from app.schemas.device_token import (
    DeviceTokenOut,
    DeviceTokenRegister,
    DeviceTokenUnregister,
)
from app.schemas.notification import NotificationOut, NotificationResponse
from app.core.deps import get_current_user, user_has_project_access
from app.models.enums import NotificationStatus, NotificationType
from app.services import device_token_service, notification_service
from app.services.authorization import has_permission
from app.services.insight_access import notification_readable
from app.services.realtime import EventType, publish_event

router = APIRouter(prefix="/notifications", tags=["Notifications"])

@router.get("", response_model=NotificationResponse)
def list_notifications(
    page: int = 1,
    limit: int = 20,
    project_id: Optional[uuid.UUID] = None,
    unread: Optional[bool] = None,
    notification_type: Optional[NotificationType] = None,
    category: Optional[str] = None,
    requires_action: Optional[bool] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    page = max(page, 1)
    limit = min(max(limit, 1), 100)
    query = db.query(Notification).filter(Notification.user_id == current_user.id)
    if project_id:
        if not user_has_project_access(db, current_user, project_id):
            raise HTTPException(status_code=403, detail="You do not have access to this project")
        query = query.filter(Notification.project_id == project_id)
    if unread is not None:
        query = query.filter(Notification.is_read == (not unread))
    if notification_type:
        query = query.filter(Notification.type == notification_type)
    if category:
        query = query.filter(Notification.category == category.upper())
    if requires_action is not None:
        query = query.filter(Notification.requires_action == requires_action)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            Notification.title.ilike(term),
            Notification.message.ilike(term),
        ))
    query = query.order_by(Notification.created_at.desc())
    visible = [n for n in query.all() if notification_readable(db,current_user,n)]
    total = len(visible)
    offset = (page - 1) * limit
    notifications = visible[offset:offset+limit]

    return {
        "items": notifications,
        "total": total,
        "page": page,
        "limit": limit,
        "totalPages": (total + limit - 1) // limit,
    }

@router.get("/unread-count")
def get_unread_count(
    project_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if project_id and not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    query = db.query(Notification).filter(Notification.user_id == current_user.id,
                                           Notification.is_read == False)
    if project_id:
        query = query.filter(Notification.project_id == project_id)
    return {"count": sum(notification_readable(db,current_user,n) for n in query.all())}


@router.post("/devices", response_model=DeviceTokenOut, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceTokenRegister,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    record = device_token_service.register_device(
        db,
        user_id=current_user.id,
        token=payload.token.strip(),
        platform=payload.platform,
        device_id=payload.device_id,
        device_name=payload.device_name,
        app_version=payload.app_version,
    )
    db.commit()
    db.refresh(record)
    return record


@router.get("/devices", response_model=List[DeviceTokenOut])
def list_devices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return device_token_service.list_devices(db, user_id=current_user.id)


@router.delete("/devices", status_code=status.HTTP_204_NO_CONTENT)
def unregister_device(
    payload: DeviceTokenUnregister,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    device_token_service.unregister_device(
        db,
        user_id=current_user.id,
        token=(payload.token or "").strip() or None,
        device_id=(payload.device_id or "").strip() or None,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _mark_all_read(project_id, db: Session, current_user: User):
    if not project_id and not has_permission(db, current_user, "task.view_all"):
        raise HTTPException(status_code=400, detail="Select a project first")
    if project_id and not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    updated = notification_service.mark_all_as_read(
        db, user_id=current_user.id, project_id=project_id
    )
    if updated:
        publish_event(
            db, event_type=EventType.NOTIFICATION_UPDATED,
            user_id=current_user.id, project_id=project_id,
        )
    db.commit()
    return {"message": "All notifications marked as read", "updated": updated}


def _mark_read(notification_id: uuid.UUID, db: Session, current_user: User):
    if not notification_service.mark_as_read(
        db, notification_id=notification_id, user_id=current_user.id
    ):
        raise HTTPException(status_code=404, detail="Notification not found")
    publish_event(
        db, event_type=EventType.NOTIFICATION_UPDATED,
        user_id=current_user.id, entity_type="NOTIFICATION", entity_id=notification_id,
    )
    db.commit()
    return {"message": "Notification marked as read"}


@router.patch("/read-all")
def mark_all_read_patch(
    project_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _mark_all_read(project_id, db, current_user)


@router.put("/read-all")
def mark_all_read(
    project_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return _mark_all_read(project_id, db, current_user)


@router.patch("/{notification_id}/read")
def mark_read_patch(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _mark_read(notification_id, db, current_user)


@router.put("/{notification_id}/read")
def mark_read(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return _mark_read(notification_id, db, current_user)


@router.get("/{notification_id}", response_model=NotificationOut)
def get_notification(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()
    if not notification or not notification_readable(db,current_user,notification):
        raise HTTPException(status_code=404, detail="Notification not found")
    return notification


@router.post("/dev/test-notification", response_model=NotificationOut)
def send_test_notification(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not settings.NOTIFICATION_DEV_TEST_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")

    notification = notification_service.notify_user(
        db,
        user_id=current_user.id,
        title="Test notification",
        message=(
            "If you can see this in your notification centre and on your "
            "device, push delivery is working."
        ),
        notification_type=NotificationType.SYSTEM,
        category=notification_service.CATEGORY_SYSTEM,
        priority=notification_service.PRIORITY_NORMAL,
        message_key="dev.testNotification",
    )
    db.commit()
    db.refresh(notification)
    return notification
