from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.enums import NotificationStatus, NotificationType, TaskStatus
from app.models.notification import Notification
from app.services.push import PushMessage, queue_push
from app.services.realtime import EventType, publish_event


CATEGORY_DIRECT = "DIRECT"
CATEGORY_WORKFLOW = "WORKFLOW"
CATEGORY_REMINDER = "REMINDERS"
CATEGORY_DEADLINE = "DEADLINE"
CATEGORY_SYSTEM = "SYSTEM"

PRIORITY_INFO = "INFO"
PRIORITY_NORMAL = "NORMAL"
PRIORITY_IMPORTANT = "IMPORTANT"
PRIORITY_CRITICAL = "CRITICAL"

PRIORITY_ORDER = (PRIORITY_INFO, PRIORITY_NORMAL, PRIORITY_IMPORTANT, PRIORITY_CRITICAL)


def priority_rank(value: str) -> int:
    try:
        return PRIORITY_ORDER.index((value or PRIORITY_NORMAL).upper())
    except ValueError:
        return PRIORITY_ORDER.index(PRIORITY_NORMAL)


def notify(
    db: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: NotificationType = NotificationType.SYSTEM,
    category: str = CATEGORY_SYSTEM,
    priority: str = PRIORITY_NORMAL,
    project_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    requires_action: bool = False,
    action_url: str | None = None,
    dedupe_key: str | None = None,
    message_key: str | None = None,
    message_params: dict | None = None,
) -> Notification | None:
    if dedupe_key:
        exists = db.query(Notification.id).filter(
            Notification.user_id == user_id,
            Notification.dedupe_key == dedupe_key,
        ).first()
        if exists:
            return None

    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        type=notification_type,
        category=category,
        priority=(priority or PRIORITY_NORMAL).upper(),
        project_id=project_id,
        task_id=task_id,
        related_entity_type=entity_type,
        related_entity_id=entity_id,
        requires_action=requires_action,
        action_url=action_url,
        dedupe_key=dedupe_key,
        message_key=message_key,
        message_params_json=message_params or {},
    )
    db.add(notification)
    db.flush()
    _fan_out(db, notification)
    return notification


def _fan_out(db: Session, notification: Notification) -> None:
    queue_push(db, notification.user_id, build_push_message(notification))
    publish_event(
        db,
        event_type=EventType.NOTIFICATION_CREATED,
        user_id=notification.user_id,
        project_id=notification.project_id,
        entity_type=notification.related_entity_type,
        entity_id=notification.related_entity_id,
    )


def build_push_message(notification: Notification) -> PushMessage:
    data = {
        "notificationId": str(notification.id),
        "type": notification.type.value if notification.type else "system",
        "category": notification.category or CATEGORY_SYSTEM,
        "priority": notification.priority or PRIORITY_NORMAL,
    }
    if notification.project_id:
        data["projectId"] = str(notification.project_id)
    if notification.task_id:
        data["taskId"] = str(notification.task_id)
    if notification.related_entity_type:
        data["entityType"] = notification.related_entity_type
    if notification.related_entity_id:
        data["entityId"] = str(notification.related_entity_id)
    if notification.message_key:
        data["messageKey"] = notification.message_key

    return PushMessage(
        title=notification.title,
        body=notification.message,
        notification_id=notification.id,
        data=data,
        click_path=f"/notifications/{notification.id}",
        collapse_key=notification.dedupe_key,
    )


def notify_user(db: Session, *, user_id: uuid.UUID, **kwargs) -> Notification | None:
    return notify(db, user_id=user_id, **kwargs)


def notify_users(db: Session, *, user_ids, **kwargs) -> list[Notification]:
    seen: set[uuid.UUID] = set()
    created: list[Notification] = []
    for user_id in user_ids:
        if not user_id or user_id in seen:
            continue
        seen.add(user_id)
        notification = notify(db, user_id=user_id, **kwargs)
        if notification is not None:
            created.append(notification)
    return created


def notify_project_users(
    db: Session,
    *,
    project_id: uuid.UUID,
    exclude_user_id: uuid.UUID | None = None,
    **kwargs,
) -> list[Notification]:
    from app.models.project import Project, ProjectMember

    project = db.get(Project, project_id)
    if project is None:
        return []

    member_query = select(ProjectMember.user_id).where(ProjectMember.project_id == project_id)
    recipient_ids = [row[0] for row in db.execute(member_query).all()]
    recipient_ids.extend([project.project_manager_id, project.owner_id])

    recipients = [uid for uid in recipient_ids if uid and uid != exclude_user_id]
    return notify_users(db, user_ids=recipients, project_id=project_id, **kwargs)


def mark_as_read(db: Session, *, notification_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    result = db.execute(
        update(Notification)
        .where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, status=NotificationStatus.READ, read_at=func.now())
    )
    if result.rowcount:
        return True
    return db.query(Notification.id).filter(
        Notification.id == notification_id, Notification.user_id == user_id
    ).first() is not None


def mark_all_as_read(
    db: Session, *, user_id: uuid.UUID, project_id: uuid.UUID | None = None
) -> int:
    statement = update(Notification).where(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    )
    if project_id:
        statement = statement.where(Notification.project_id == project_id)
    result = db.execute(
        statement.values(is_read=True, status=NotificationStatus.READ, read_at=func.now())
    )
    return int(result.rowcount or 0)


def unread_count(
    db: Session, *, user_id: uuid.UUID, project_id: uuid.UUID | None = None
) -> int:
    statement = select(func.count(Notification.id)).where(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    )
    if project_id:
        statement = statement.where(Notification.project_id == project_id)
    return int(db.execute(statement).scalar() or 0)


CLOSED_TASK_STATUSES = {TaskStatus.DONE, TaskStatus.CANCELLED}


def deadline_stage(task, today: date) -> tuple[str, str] | None:
    if task.status in CLOSED_TASK_STATUSES or not task.planned_end_date:
        return None
    days_remaining = (task.planned_end_date - today).days
    if days_remaining == 1:
        return "DUE_TOMORROW", PRIORITY_NORMAL
    if days_remaining == 0:
        return "DUE_TODAY", PRIORITY_IMPORTANT
    if days_remaining < 0:
        overdue_days = -days_remaining
        if overdue_days >= 7:
            return "OVERDUE_WEEK", PRIORITY_CRITICAL
        if overdue_days >= 3:
            return "OVERDUE_SEVERAL", PRIORITY_IMPORTANT
        return "OVERDUE", PRIORITY_IMPORTANT
    return None


def escalate_for_context(task, stage: str, priority: str) -> str:
    if not stage.startswith("OVERDUE"):
        return priority
    if task.is_critical_path or getattr(task, "dependents", None):
        return PRIORITY_CRITICAL
    return priority


DEADLINE_TEXT = {
    "DUE_TOMORROW": ("Task due tomorrow", "{name} is due tomorrow."),
    "DUE_TODAY": ("Task due today", "{name} is due today."),
    "OVERDUE": ("Task overdue", "{name} is overdue."),
    "OVERDUE_SEVERAL": ("Task overdue", "{name} has been overdue for several days."),
    "OVERDUE_WEEK": ("Task overdue", "{name} has been overdue for more than a week."),
}


def notify_task_deadline(db: Session, task, project, recipient_ids, stage: str, priority: str) -> int:
    title, template = DEADLINE_TEXT[stage]
    critical = priority == PRIORITY_CRITICAL and stage.startswith("OVERDUE")
    message = template.format(name=task.name)
    if critical:
        message += " It is on the critical path or has dependent work."
    created = 0
    for user_id in recipient_ids:
        if not user_id:
            continue
        result = notify(
            db, user_id=user_id,
            title=("Critical: " + title) if critical else title,
            message=message,
            notification_type=(
                NotificationType.TASK_OVERDUE if stage.startswith("OVERDUE")
                else NotificationType.TASK_UPDATED
            ),
            category=CATEGORY_DEADLINE,
            priority=priority,
            project_id=task.project_id,
            task_id=task.id,
            entity_type="TASK",
            entity_id=task.id,
            requires_action=True,
            dedupe_key=f"task-deadline:{task.id}:{stage}",
            message_key=f"taskDeadline.{stage}",
            message_params={"name": task.name, "critical": critical},
        )
        created += int(result is not None)
    return created
