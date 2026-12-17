from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.ai_intelligence import list_insights
from app.api.scheduling import calculate_critical_path, get_delay_analysis, get_gantt_data
from app.db.database import SessionLocal
from app.models.enums import ProjectStatus, UserStatus
from app.models.permission import UserPermissionOverride
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.services.authorization import has_permission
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
        "DELETE FROM user_permission_overrides WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM ai_insights WHERE project_id = ANY(:projects)",
        "DELETE FROM tasks WHERE project_id = ANY(:projects) OR created_by_id = ANY(:users)",
        "DELETE FROM notifications WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM audit_logs WHERE project_id = ANY(:projects) OR actor_id = ANY(:users)",
        "DELETE FROM project_members WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM projects WHERE id = ANY(:projects)",
        "DELETE FROM users WHERE id = ANY(:users)",
    ):
        db.execute(text(statement), params)
    db.commit()


@pytest.fixture()
def world(db):
    suffix = uuid4().hex[:10]

    def user(name, role):
        person = with_office_role(db, User(full_name=name, email=f"{name.lower()}-{suffix}@test.local",
                                           hashed_password="x", status=UserStatus.ACTIVE), role)
        db.add(person)
        return person

    people = {
        "admin": user("RbacAdmin", "org_admin"),
        "outside_admin": user("RbacOutsideAdmin", "org_admin"),
        "manager": user("RbacPm", "project_manager"),
        "owner": user("RbacOwner", "client_representative"),
        "consultant": user("RbacConsultant", "legacy_consultant"),
        "consultant_engineer": user("RbacConsultantEngineer", "senior_engineer"),
        "engineer": user("RbacEngineer", "contractor_representative"),
        "worker": user("RbacWorker", "archived_field_staff"),
    }
    db.flush()

    project = Project(name=f"RBAC Coverage Project {suffix}", status=ProjectStatus.ACTIVE,
                      owner_id=people["owner"].id, project_manager_id=people["manager"].id)
    db.add(project)
    db.flush()
    for key in ("admin", "manager", "consultant", "consultant_engineer", "engineer", "worker"):
        db.add(ProjectMember(project_id=project.id, user_id=people[key].id,
                             is_active=True))
    db.flush()

    people["project"] = project
    user_ids = [person.id for person in people.values() if isinstance(person, User)]
    try:
        yield people
    finally:
        _purge(db, [project.id], user_ids)


def _grant(db, user, code, allowed=True, project_id=None):
    db.add(UserPermissionOverride(user_id=user.id, permission_code=code, allowed=allowed, project_id=project_id))
    db.flush()


def _configure_role(db, user, code, allowed):
    from app.models.rbac import Role, RolePermission
    from app.services import rbac
    from uuid import uuid4 as _uuid4

    source = rbac.get_role(db, user.org_role_id)
    assert source is not None, "the fixture should have given this account a role"
    copy = Role(
        organization_id=source.organization_id, code=f"{source.code}-{_uuid4().hex[:8]}",
        name_en=source.name_en, scope=source.scope,
        is_internal_only=source.is_internal_only, is_system=False,
        rank=source.rank,
    )
    db.add(copy)
    db.flush()
    for existing in rbac.role_permission_codes(db, source.id):
        db.add(RolePermission(role_id=copy.id, permission_code=existing, allowed=True))
    db.flush()
    user.org_role_id = copy.id
    rbac.set_role_permission(db, role=copy, code=code, allowed=allowed)
    db.flush()


def test_the_default_holders_can_see_the_gantt(db, world):
    for key in ("admin", "manager", "consultant", "owner"):
        result = get_gantt_data(world["project"].id, db=db, current_user=world[key])
        assert "tasks" in result


def test_an_administrator_not_on_the_project_does_not_reach_its_schedule_or_insights(db, world):
    with pytest.raises(HTTPException) as error:
        get_gantt_data(world["project"].id, db=db, current_user=world["outside_admin"])
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        list_insights(world["project"].id, db=db, current_user=world["outside_admin"], page=1, page_size=50)
    assert error.value.status_code == 403


def test_a_worker_member_no_longer_reaches_the_schedule(db, world):
    with pytest.raises(HTTPException) as error:
        get_gantt_data(world["project"].id, db=db, current_user=world["worker"])
    assert error.value.status_code == 403


def test_an_engineer_member_still_cannot_see_the_portfolio_schedule(db, world):
    with pytest.raises(HTTPException) as error:
        get_gantt_data(world["project"].id, db=db, current_user=world["engineer"])
    assert error.value.status_code == 403


def test_a_consultant_engineer_is_intentionally_excluded_from_the_portfolio_schedule(db, world):
    with pytest.raises(HTTPException) as error:
        get_gantt_data(world["project"].id, db=db, current_user=world["consultant_engineer"])
    assert error.value.status_code == 403


def test_an_administrator_can_still_grant_a_specific_consultant_engineer_the_schedule(db, world):
    _grant(db, world["consultant_engineer"], "schedule.view", project_id=world["project"].id)
    assert get_gantt_data(world["project"].id, db=db, current_user=world["consultant_engineer"])
    with pytest.raises(HTTPException):
        get_gantt_data(world["project"].id, db=db, current_user=world["engineer"])


def test_revoking_schedule_view_from_consultants_blocks_the_endpoint(db, world):
    assert get_gantt_data(world["project"].id, db=db, current_user=world["consultant"])
    _configure_role(db, world["consultant"], "schedule.view", False)
    with pytest.raises(HTTPException) as error:
        get_gantt_data(world["project"].id, db=db, current_user=world["consultant"])
    assert error.value.status_code == 403


def test_granting_schedule_view_lets_a_worker_in_without_widening_membership(db, world):
    _grant(db, world["worker"], "schedule.view")
    assert get_gantt_data(world["project"].id, db=db, current_user=world["worker"])

    outsider = with_office_role(db, User(full_name="RbacOutsider", email=f"outsider-{uuid4().hex[:8]}@test.local",
                                         hashed_password="x", status=UserStatus.ACTIVE), "archived_field_staff")
    db.add(outsider)
    db.flush()
    _grant(db, outsider, "schedule.view")
    try:
        with pytest.raises(HTTPException) as error:
            get_gantt_data(world["project"].id, db=db, current_user=outsider)
        assert error.value.status_code == 403
    finally:
        _purge(db, [], [outsider.id])


def test_critical_path_and_delay_analysis_follow_the_same_rule(db, world):
    assert calculate_critical_path(world["project"].id, db=db, current_user=world["manager"]) is not None
    assert get_delay_analysis(world["project"].id, db=db, current_user=world["manager"]) is not None
    with pytest.raises(HTTPException):
        calculate_critical_path(world["project"].id, db=db, current_user=world["worker"])
    with pytest.raises(HTTPException):
        get_delay_analysis(world["project"].id, db=db, current_user=world["worker"])


def test_the_default_holders_can_list_insights(db, world):
    for key in ("admin", "manager", "consultant", "engineer", "owner"):
        assert list_insights(world["project"].id, db=db, current_user=world[key], page=1, page_size=50) == []


def test_a_worker_member_cannot_list_ai_insights(db, world):
    with pytest.raises(HTTPException) as error:
        list_insights(world["project"].id, db=db, current_user=world["worker"], page=1, page_size=50)
    assert error.value.status_code == 403


def test_revoking_ai_view_insights_from_engineers_blocks_the_endpoint(db, world):
    assert list_insights(world["project"].id, db=db, current_user=world["engineer"], page=1, page_size=50) == []
    _configure_role(db, world["engineer"], "ai.view_insights", False)
    with pytest.raises(HTTPException) as error:
        list_insights(world["project"].id, db=db, current_user=world["engineer"], page=1, page_size=50)
    assert error.value.status_code == 403


def test_a_grant_of_ai_view_insights_still_requires_project_access(db, world):
    _grant(db, world["engineer"], "ai.view_insights")
    assert list_insights(world["project"].id, db=db, current_user=world["engineer"], page=1, page_size=50) == []

    outsider = with_office_role(db, User(full_name="RbacAiOutsider", email=f"ai-outsider-{uuid4().hex[:8]}@test.local",
                                         hashed_password="x", status=UserStatus.ACTIVE), "contractor_representative")
    db.add(outsider)
    db.flush()
    _grant(db, outsider, "ai.view_insights")
    try:
        with pytest.raises(HTTPException) as error:
            list_insights(world["project"].id, db=db, current_user=outsider, page=1, page_size=50)
        assert error.value.status_code == 403
    finally:
        _purge(db, [], [outsider.id])


def test_owner_holds_ai_view_insights_by_default_matching_shipped_frontend_routing(db, world):
    assert has_permission(db, world["owner"], "ai.view_insights", world["project"].id)


def test_a_deactivated_account_holds_neither_migrated_permission(db, world):
    world["manager"].status = UserStatus.SUSPENDED
    db.flush()
    assert not has_permission(db, world["manager"], "schedule.view", world["project"].id)
    assert not has_permission(db, world["manager"], "ai.view_insights", world["project"].id)
