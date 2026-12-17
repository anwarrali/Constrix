import inspect
import re
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import app.api.users as users_module
from app.api.users import permanently_delete_user
from app.db.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.enums import (
    ConversationType,
    EngineerDiscipline,
    ProjectStatus,
    UserStatus,
)
from app.models.message import Conversation, Message
from app.models.notification import Notification
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.step_up import StepUpGrant
from app.models.user import EngineerProfile, User
from app.models.collaboration import SiteVisit
from datetime import datetime, timedelta, timezone
from tests.office_roles import with_office_role


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:  # pragma: no cover - only without a database
        session.close()
        pytest.skip("database is not reachable")
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _purge(db, project_ids, user_ids):
    db.rollback()
    params = {"projects": list(project_ids), "users": list(user_ids)}
    for statement in (
        "DELETE FROM messages WHERE sender_id = ANY(:users)",
        "DELETE FROM conversation_participants WHERE user_id = ANY(:users)",
        "DELETE FROM conversations WHERE project_id = ANY(:projects) OR created_by_id = ANY(:users)",
        "DELETE FROM site_visit_participants WHERE user_id = ANY(:users)",
        "DELETE FROM site_visits WHERE project_id = ANY(:projects)",
        "DELETE FROM notifications WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM audit_logs WHERE project_id = ANY(:projects) OR actor_id = ANY(:users)",
        "DELETE FROM task_assignees WHERE task_id IN (SELECT id FROM tasks WHERE project_id = ANY(:projects))",
        "DELETE FROM tasks WHERE project_id = ANY(:projects) OR created_by_id = ANY(:users)",
        "DELETE FROM engineer_profiles WHERE user_id = ANY(:users)",
        "DELETE FROM project_members WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM projects WHERE id = ANY(:projects)",
        "DELETE FROM users WHERE id = ANY(:users)",
    ):
        db.execute(text(statement), params)
    db.commit()


@pytest.fixture()
def world(db):
    suffix = uuid4().hex[:10]

    def user(name, role="engineer"):
        person = with_office_role(db, User(full_name=name, email=f"{name.lower()}-{suffix}@example.com",
                                           hashed_password="x", status=UserStatus.ACTIVE), role)
        db.add(person)
        return person

    people = {
        "admin": user("DeleteAdmin", "org_admin"),
        "other_admin": user("DeleteOtherAdmin", "org_admin"),
        "clean": user("DeleteClean"),
        "messenger": user("DeleteMessenger"),
        "convo_creator": user("DeleteConvoCreator"),
        "visit_engineer": user("DeleteVisitEngineer"),
        "notified": user("DeleteNotified"),
        "member": user("DeleteMember"),
        "has_profile": user("DeleteHasProfile"),
        "assignee": user("DeleteAssignee"),
        "audited": user("DeleteAudited"),
        "reviewer": user("DeleteReviewer"),
    }
    db.flush()

    project = Project(name=f"Delete User Project {suffix}", status=ProjectStatus.ACTIVE,
                      owner_id=people["admin"].id)
    db.add(project)
    db.flush()

    convo = Conversation(project_id=project.id, type=ConversationType.PROJECT_CHANNEL,
                         created_by_id=people["admin"].id, title="General")
    db.add(convo)
    db.flush()
    db.add(Message(conversation_id=convo.id, sender_id=people["messenger"].id, content="hello"))

    db.add(Conversation(project_id=project.id, type=ConversationType.PROJECT_CHANNEL,
                        created_by_id=people["convo_creator"].id, title="Created by target"))

    now = datetime.now(timezone.utc)
    db.add(SiteVisit(project_id=project.id, engineer_id=people["visit_engineer"].id,
                     created_by_id=people["admin"].id, title="Foundation check",
                     scheduled_start=now, scheduled_end=now + timedelta(hours=1),
                     visit_type="inspection"))

    db.add(Notification(user_id=people["notified"].id, title="Hi", message="body"))

    db.add(ProjectMember(project_id=project.id, user_id=people["member"].id, is_active=True))

    db.add(EngineerProfile(user_id=people["has_profile"].id, discipline=EngineerDiscipline.CIVIL))

    task = Task(project_id=project.id, task_code=f"T-{suffix}", name="Task",
               discipline="civil", created_by_id=people["admin"].id,
               reviewed_by_id=people["reviewer"].id)
    task.assignees = [people["assignee"]]
    db.add(task)

    db.add(AuditLog(actor_id=people["audited"].id, action="created", entity_type="project",
                    entity_id=project.id, project_id=project.id))
    db.flush()

    people["project"] = project
    people["task"] = task
    user_ids = [person.id for person in people.values() if isinstance(person, User)]
    try:
        yield people
    finally:
        _purge(db, [project.id], user_ids)


def _delete(db, target, actor):
    db.add(StepUpGrant(
        user_id=actor.id, purpose="admin.delete_user",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    ))
    db.flush()
    return permanently_delete_user(target.id, db=db, current_user=actor)


def test_every_restrict_foreign_key_to_users_has_a_blocker_check(db):
    rows = db.execute(text("""
        select tc.table_name, kcu.column_name
        from information_schema.table_constraints tc
        join information_schema.key_column_usage kcu
          on tc.constraint_name = kcu.constraint_name and tc.table_schema = kcu.table_schema
        join information_schema.constraint_column_usage ccu
          on tc.constraint_name = ccu.constraint_name and tc.table_schema = ccu.table_schema
        join information_schema.referential_constraints rc
          on tc.constraint_name = rc.constraint_name and tc.table_schema = rc.constraint_schema
        where tc.constraint_type = 'FOREIGN KEY' and ccu.table_name = 'users' and rc.delete_rule = 'RESTRICT'
    """)).all()
    restrict_fks = {(row[0], row[1]) for row in rows}
    assert restrict_fks, "expected at least the known RESTRICT foreign keys onto users.id"

    source = inspect.getsource(permanently_delete_user)
    checked_table_columns = set()
    unresolved_classes = set()
    for class_name, column in re.findall(r"(\w+)\.(\w+_id)\s*==", source):
        model = getattr(users_module, class_name, None)
        table = getattr(model, "__tablename__", None)
        if table:
            checked_table_columns.add((table, column))
        else:
            unresolved_classes.add(class_name)

    unresolved_classes -= {"c"}
    assert not unresolved_classes, (
        f"could not resolve these classes referenced in permanently_delete_user "
        f"to an imported model's table (add the import or extend this test's "
        f"allowlist if this is intentional): {unresolved_classes}"
    )

    missing = sorted(f"{table}.{column}" for table, column in restrict_fks
                     if (table, column) not in checked_table_columns)
    assert missing == [], f"blockers dict is missing RESTRICT-linked columns: {missing}"


def test_message_sender_is_not_a_real_attribute_error(db, world):
    with pytest.raises(HTTPException) as error:
        _delete(db, world["messenger"], world["admin"])
    assert error.value.status_code == 409
    assert "messages" in error.value.detail


def test_a_conversation_creator_is_blocked(db, world):
    with pytest.raises(HTTPException) as error:
        _delete(db, world["convo_creator"], world["admin"])
    assert error.value.status_code == 409
    assert "conversations created" in error.value.detail


def test_a_site_visit_engineer_is_blocked(db, world):
    with pytest.raises(HTTPException) as error:
        _delete(db, world["visit_engineer"], world["admin"])
    assert error.value.status_code == 409
    assert "site visits" in error.value.detail


def test_a_user_with_only_notifications_can_be_deleted(db, world):
    target_id = world["notified"].id
    result = _delete(db, world["notified"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None
    assert db.query(Notification).filter(Notification.user_id == target_id).first() is None


def test_a_user_with_only_project_membership_can_be_deleted(db, world):
    target_id = world["member"].id
    result = _delete(db, world["member"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None
    assert db.query(ProjectMember).filter(ProjectMember.user_id == target_id).first() is None


def test_a_user_with_an_engineer_profile_can_be_deleted(db, world):
    target_id = world["has_profile"].id
    result = _delete(db, world["has_profile"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None
    assert db.query(EngineerProfile).filter(EngineerProfile.user_id == target_id).first() is None


def test_a_user_with_only_a_task_assignment_can_be_deleted(db, world):
    target_id = world["assignee"].id
    task_id = world["task"].id
    result = _delete(db, world["assignee"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None
    db.expire_all()
    assert db.get(Task, task_id) is not None


def test_a_user_named_as_an_old_audit_actor_can_be_deleted_and_history_survives(db, world):
    target_id = world["audited"].id
    old_audit_id = db.query(AuditLog.id).filter(AuditLog.actor_id == target_id).scalar()
    assert old_audit_id is not None

    result = _delete(db, world["audited"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None

    db.expire_all()
    preserved = db.get(AuditLog, old_audit_id)
    assert preserved is not None, "the historical audit row must survive the actor's deletion"
    assert preserved.actor_id is None

    deletion_audit = db.query(AuditLog).filter(
        AuditLog.entity_id == target_id, AuditLog.action == "permanently_deleted",
    ).first()
    assert deletion_audit is not None, "the deletion itself must be recorded"


def test_a_user_named_as_a_task_reviewer_can_be_deleted(db, world):
    target_id = world["reviewer"].id
    task_id = world["task"].id
    result = _delete(db, world["reviewer"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None

    db.expire_all()
    task = db.get(Task, task_id)
    assert task is not None
    assert task.reviewed_by_id is None


def test_a_clean_user_can_be_deleted(db, world):
    target_id = world["clean"].id
    result = _delete(db, world["clean"], world["admin"])
    assert result == {"message": "User permanently deleted"}
    assert db.get(User, target_id) is None


def test_deleting_the_same_user_twice_is_a_404_not_a_second_500(db, world):
    _delete(db, world["clean"], world["admin"])
    with pytest.raises(HTTPException) as error:
        _delete(db, world["clean"], world["admin"])
    assert error.value.status_code == 404


def test_an_administrator_cannot_delete_their_own_account(db, world):
    with pytest.raises(HTTPException) as error:
        _delete(db, world["admin"], world["admin"])
    assert error.value.status_code == 400


def test_deleting_a_blocked_user_does_not_touch_unrelated_real_data(db, world):
    project_id = world["project"].id
    target_id = world["messenger"].id
    with pytest.raises(HTTPException) as error:
        _delete(db, world["messenger"], world["admin"])
    assert error.value.status_code == 409
    assert db.get(Project, project_id) is not None
    assert db.get(User, target_id) is not None
