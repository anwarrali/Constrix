from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.projects import get_project_by_id
from app.db.database import SessionLocal
from app.models.enums import ProjectStatus, UserStatus
from app.models.permission import UserPermissionOverride
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.services import rbac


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


@pytest.fixture()
def world(db):
    suffix = uuid4().hex[:10]
    rbac.seed_disciplines(db)
    roles = rbac.seed_roles(db)
    office = rbac.ensure_tenant_organization(db)

    def user(name, role_code, legacy):
        person = User(
            full_name=name, email=f"{name.lower()}-{suffix}@example.com",
            hashed_password="x", status=UserStatus.ACTIVE,
            company_id=office.id, org_role_id=roles[role_code].id,
            is_internal=roles[role_code].is_internal_only,
        )
        db.add(person)
        db.flush()
        return person

    manager = user("ProjPm", "project_manager", "project_manager")
    staffer = user("ProjStaff", "office_staff", "engineer")
    project = Project(
        name=f"Read Project {suffix}", status=ProjectStatus.ACTIVE,
        company_id=office.id, project_manager_id=manager.id,
        budget_total=1_000_000, budget_spent=250_000,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=staffer.id, is_active=True))
    db.flush()
    return {"project": project, "manager": manager, "staffer": staffer}


def test_reading_a_project_returns_it(db, world):
    result = get_project_by_id(
        project=world["project"], db=db, current_user=world["manager"],
    )
    assert result.id == world["project"].id
    assert result.name == world["project"].name


def test_commercial_figures_follow_the_cost_permission(db, world):
    seen_by_manager = get_project_by_id(
        project=world["project"], db=db, current_user=world["manager"],
    )
    assert seen_by_manager.budget_total is not None
    assert seen_by_manager.budget_spent is not None

    db.expire(world["project"])
    seen_by_engineer = get_project_by_id(
        project=world["project"], db=db, current_user=world["staffer"],
    )
    assert seen_by_engineer.budget_total is None
    assert seen_by_engineer.budget_spent is None
