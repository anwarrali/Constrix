from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dashboard import get_dashboard_stats
from app.api.projects import list_projects
from app.core.deps import accessible_project_ids, user_can_see_project_record, user_has_project_access
from app.core.permission_catalogue import BY_CODE
from app.db.database import SessionLocal
from app.models.enums import ProjectStatus, UserStatus
from app.models.permission import UserPermissionOverride
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.services.authorization import can_view_all_projects_effective, has_permission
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
        person = with_office_role(db, User(full_name=name, email=f"{name.lower()}-{suffix}@example.com",
                                           hashed_password="x", status=UserStatus.ACTIVE), role)
        db.add(person)
        return person

    people = {
        "admin": user("VapAdmin", "org_admin"),
        "owner": user("VapOwner", "client_representative"),
        "pm_a": user("VapPmA", "project_manager"),
        "pm_b": user("VapPmB", "project_manager"),
        "consultant": user("VapConsultant", "legacy_consultant"),
        "engineer": user("VapEngineer", "contractor_representative"),
        "worker": user("VapWorker", "archived_field_staff"),
        "outsider": user("VapOutsider", "archived_field_staff"),
    }
    db.flush()

    project_a = Project(name=f"View-All Project A {suffix}", status=ProjectStatus.ACTIVE,
                        owner_id=people["owner"].id, project_manager_id=people["pm_a"].id)
    project_b = Project(name=f"View-All Project B {suffix}", status=ProjectStatus.ACTIVE,
                        owner_id=people["owner"].id, project_manager_id=people["pm_b"].id)
    db.add_all([project_a, project_b])
    db.flush()
    for key in ("pm_a", "consultant", "engineer", "worker"):
        db.add(ProjectMember(project_id=project_a.id, user_id=people[key].id, is_active=True))
    db.add(ProjectMember(project_id=project_b.id, user_id=people["pm_b"].id, is_active=True))
    db.flush()

    people["project_a"] = project_a
    people["project_b"] = project_b
    user_ids = [person.id for person in people.values() if isinstance(person, User)]
    try:
        yield people
    finally:
        _purge(db, [project_a.id, project_b.id], user_ids)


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


def test_platform_view_all_projects_is_not_project_scoped():
    assert BY_CODE["platform.view_all_projects"].project_scoped is False


def test_admin_sees_every_project_by_default(db, world):
    assert user_can_see_project_record(db, world["admin"], world["project_a"].id)
    assert user_can_see_project_record(db, world["admin"], world["project_b"].id)
    ids = {project.id for project in list_projects(db=db, current_user=world["admin"]).data}
    assert {world["project_a"].id, world["project_b"].id} <= ids


def test_admin_does_not_work_in_projects_they_are_not_on(db, world):
    assert not user_has_project_access(db, world["admin"], world["project_a"].id)
    assert not user_has_project_access(db, world["admin"], world["project_b"].id)
    assert accessible_project_ids(db, world["admin"]) == []
    assert not has_permission(db, world["admin"], "task.view", world["project_a"].id)
    assert has_permission(db, world["admin"], "project.manage_members", world["project_a"].id)


def test_platform_work_in_all_projects_is_not_project_scoped():
    assert BY_CODE["platform.work_in_all_projects"].project_scoped is False


def test_a_pm_does_not_see_the_other_pms_project_by_default(db, world):
    assert user_has_project_access(db, world["pm_a"], world["project_a"].id)
    assert not user_has_project_access(db, world["pm_a"], world["project_b"].id)
    assert accessible_project_ids(db, world["pm_a"]) == [world["project_a"].id]


def test_a_project_member_does_not_see_an_unrelated_project_by_default(db, world):
    for key in ("consultant", "engineer", "worker"):
        assert user_has_project_access(db, world[key], world["project_a"].id)
        assert not user_has_project_access(db, world[key], world["project_b"].id)


def test_an_outsider_sees_nothing_by_default(db, world):
    assert not user_has_project_access(db, world["outsider"], world["project_a"].id)
    assert not user_has_project_access(db, world["outsider"], world["project_b"].id)
    assert accessible_project_ids(db, world["outsider"]) == []


def test_the_list_projects_endpoint_keeps_a_pm_scoped_to_their_own_project_by_default(db, world):
    result = list_projects(db=db, current_user=world["pm_a"])
    ids = {project.id for project in result.data}
    assert world["project_a"].id in ids
    assert world["project_b"].id not in ids


def test_granting_view_all_projects_to_a_pm_lets_them_see_the_other_pms_project(db, world):
    _grant(db, world["pm_b"], "platform.view_all_projects")
    assert user_can_see_project_record(db, world["pm_b"], world["project_a"].id)
    assert not user_has_project_access(db, world["pm_b"], world["project_a"].id)

    result = list_projects(db=db, current_user=world["pm_b"])
    ids = {project.id for project in result.data}
    assert world["project_a"].id in ids
    assert world["project_b"].id in ids


def test_granting_view_all_projects_also_widens_the_portfolio_dashboard(db, world):
    without_grant = get_dashboard_stats(db=db, current_user=world["pm_b"])
    names_without = {row["name"] for row in without_grant["taskCompletion"]}
    assert world["project_a"].name not in names_without
    assert world["project_b"].name in names_without

    _grant(db, world["pm_b"], "platform.work_in_all_projects")
    with_grant = get_dashboard_stats(db=db, current_user=_as_fresh_object(world["pm_b"]))
    names_with = {row["name"] for row in with_grant["taskCompletion"]}
    assert world["project_a"].name in names_with
    assert world["project_b"].name in names_with


def test_granting_view_all_projects_to_a_worker_bypasses_membership_for_the_record(db, world):
    _grant(db, world["outsider"], "platform.view_all_projects")
    assert user_can_see_project_record(db, world["outsider"], world["project_a"].id)
    assert user_can_see_project_record(db, world["outsider"], world["project_b"].id)
    assert not user_has_project_access(db, world["outsider"], world["project_b"].id)


def test_granting_work_in_all_projects_bypasses_membership_for_the_work(db, world):
    _grant(db, world["outsider"], "platform.work_in_all_projects")
    assert user_has_project_access(db, world["outsider"], world["project_a"].id)
    assert user_has_project_access(db, world["outsider"], world["project_b"].id)
    assert accessible_project_ids(db, world["outsider"]) is None


def test_office_leadership_works_in_every_project_by_default(db, world):
    director = with_office_role(db, User(full_name="VapDirector", email=f"vapdir-{uuid4().hex[:8]}@example.com",
                                         hashed_password="x", status=UserStatus.ACTIVE), "office_director")
    db.add(director)
    db.flush()
    assert user_has_project_access(db, director, world["project_b"].id)
    assert accessible_project_ids(db, director) is None


def test_granting_is_scoped_to_the_specific_user_not_every_worker(db, world):
    _grant(db, world["outsider"], "platform.view_all_projects")
    assert not user_has_project_access(db, world["worker"], world["project_b"].id)


def _as_fresh_object(user: User) -> User:
    return User(
        id=user.id, status=user.status,
        org_role_id=user.org_role_id, is_internal=user.is_internal,
    )


def test_revoking_view_all_projects_from_the_admin_role_actually_restricts_admins(db, world):
    assert user_can_see_project_record(db, world["admin"], world["project_b"].id)
    _configure_role(db, world["admin"], "platform.view_all_projects", False)

    admin = _as_fresh_object(world["admin"])
    assert not user_can_see_project_record(db, admin, world["project_b"].id)
    assert world["project_b"].id not in {project.id for project in list_projects(db=db, current_user=admin).data}
    assert has_permission(db, admin, "platform.manage_permissions")
    assert has_permission(db, admin, "platform.manage_users")


def test_revoking_view_all_projects_does_not_touch_ordinary_project_membership(db, world):
    _configure_role(db, world["admin"], "platform.view_all_projects", False)
    admin = _as_fresh_object(world["admin"])
    assert not user_has_project_access(db, admin, world["project_a"].id)


def test_a_deactivated_account_never_gets_the_bypass_even_if_granted(db, world):
    _grant(db, world["outsider"], "platform.view_all_projects")
    world["outsider"].status = UserStatus.SUSPENDED
    db.flush()
    assert can_view_all_projects_effective(db, world["outsider"]) is False
    assert not user_has_project_access(db, world["outsider"], world["project_a"].id)


def test_granting_view_all_projects_does_not_grant_management_authority(db, world):
    from app.services.authorization import manageable_project
    _grant(db, world["pm_b"], "platform.view_all_projects")
    assert user_can_see_project_record(db, world["pm_b"], world["project_a"].id)
    with pytest.raises(HTTPException) as error:
        manageable_project(db, world["pm_b"], world["project_a"].id, "project.edit")
    assert error.value.status_code == 403


def test_repeated_calls_on_the_same_user_object_do_not_recurse_or_change_answer(db, world):
    for _ in range(50):
        assert user_can_see_project_record(db, world["admin"], world["project_a"].id) is True
        assert user_has_project_access(db, world["admin"], world["project_b"].id) is False


def test_the_per_request_cache_does_not_leak_across_different_user_objects(db, world):
    _grant(db, world["pm_b"], "platform.view_all_projects")
    assert can_view_all_projects_effective(db, world["pm_b"]) is True
    assert can_view_all_projects_effective(db, world["pm_a"]) is False


def test_a_different_user_object_for_the_same_row_does_not_read_a_stale_cached_answer(db, world):
    assert can_view_all_projects_effective(db, world["pm_b"]) is False
    _grant(db, world["pm_b"], "platform.view_all_projects")

    reloaded = _as_fresh_object(world["pm_b"])
    assert reloaded is not world["pm_b"]
    assert can_view_all_projects_effective(db, reloaded) is True
