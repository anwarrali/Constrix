from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.projects import list_projects
from app.db.database import SessionLocal
from app.models.company import Company
from app.models.enums import ProjectStatus, UserStatus
from app.models.project import Project, ProjectMember
from app.models.user import User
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


def _purge(db, project_ids, user_ids, company_ids):
    db.rollback()
    params = {"projects": list(project_ids), "users": list(user_ids), "companies": list(company_ids)}
    for statement in (
        "DELETE FROM project_members WHERE project_id = ANY(:projects) OR user_id = ANY(:users)",
        "DELETE FROM projects WHERE id = ANY(:projects)",
        "DELETE FROM users WHERE id = ANY(:users)",
        "DELETE FROM companies WHERE id = ANY(:companies)",
    ):
        db.execute(text(statement), params)
    db.commit()


@pytest.fixture()
def world(db):
    suffix = uuid4().hex[:10]

    owner_co = Company(name=f"Owner Co {suffix}")
    contractor_co = Company(name=f"Contractor Co {suffix}")
    unrelated_co = Company(name=f"Unrelated Co {suffix}")
    db.add_all([owner_co, contractor_co, unrelated_co])
    db.flush()

    def user(name, role, company=None):
        person = with_office_role(db, User(full_name=name, email=f"{name.lower()}-{suffix}@example.com",
                                           hashed_password="x", status=UserStatus.ACTIVE,
                                           company_id=company.id if company else None), role)
        db.add(person)
        return person

    people = {
        "admin": user("CoAdmin", "org_admin", owner_co),
        "owner": user("CoOwner", "client_representative", owner_co),
        "same_company_engineer": user("CoSameEngineer", "contractor_representative", owner_co),
        "cross_company_engineer": user("CoCrossEngineer", "contractor_representative", contractor_co),
        "no_company_engineer": user("CoNoCompanyEngineer", "contractor_representative", None),
        "unrelated_outsider": user("CoOutsider", "contractor_representative", unrelated_co),
    }
    db.flush()

    project = Project(name=f"Company Scoping Project {suffix}", status=ProjectStatus.ACTIVE,
                      owner_id=people["owner"].id, company_id=owner_co.id)
    db.add(project)
    db.flush()
    for key in ("same_company_engineer", "cross_company_engineer", "no_company_engineer"):
        db.add(ProjectMember(project_id=project.id, user_id=people[key].id, is_active=True))
    db.flush()

    people["project"] = project
    people["owner_co"] = owner_co
    user_ids = [person.id for person in people.values() if isinstance(person, User)]
    try:
        yield people
    finally:
        _purge(db, [project.id], user_ids, [owner_co.id, contractor_co.id, unrelated_co.id])


def _visible_ids(db, user, **kwargs):
    response = list_projects(db=db, current_user=user, **kwargs)
    return {project.id for project in response.data}


def test_a_same_company_member_sees_the_project(db, world):
    assert world["project"].id in _visible_ids(db, world["same_company_engineer"])


def test_a_cross_company_member_still_sees_the_project(db, world):
    assert world["project"].id in _visible_ids(db, world["cross_company_engineer"])


def test_a_member_with_no_company_sees_the_project(db, world):
    assert world["project"].id in _visible_ids(db, world["no_company_engineer"])


def test_a_non_member_from_an_unrelated_company_does_not_see_it(db, world):
    assert world["project"].id not in _visible_ids(db, world["unrelated_outsider"])


def test_an_administrator_sees_it_regardless_of_company(db, world):
    assert world["project"].id in _visible_ids(db, world["admin"])


def test_project_list_agrees_with_direct_project_access(db, world):
    from app.core.deps import user_has_project_access

    for key in ("same_company_engineer", "cross_company_engineer", "no_company_engineer"):
        listed = world["project"].id in _visible_ids(db, world[key])
        direct = user_has_project_access(db, world[key], world["project"].id)
        assert listed == direct is True, key

    listed = world["project"].id in _visible_ids(db, world["unrelated_outsider"])
    direct = user_has_project_access(db, world["unrelated_outsider"], world["project"].id)
    assert listed == direct is False
