from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.cost_validations import (
    get_cost_validation_by_id,
    get_cost_validations_by_project,
    list_cost_validations,
)
from app.db.database import SessionLocal
from app.models.cost_validation import CostValidation
from app.models.enums import CostValidationStatus, ProjectStatus, UserStatus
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


def _purge(db, project_ids, user_ids):
    db.rollback()
    params = {"projects": list(project_ids), "users": list(user_ids)}
    for statement in (
        "DELETE FROM cost_validations WHERE project_id = ANY(:projects)",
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
        "admin": user("CostAdmin", "org_admin"),
        "director": user("CostDirector", "office_director"),
        "manager": user("CostPm", "project_manager"),
        "owner": user("CostOwner", "client_representative"),
        "engineer": user("CostEngineer", "engineer"),
        "outsider": user("CostOutsider", "engineer"),
    }
    db.flush()

    project = Project(name=f"Cost Validation Project {suffix}", status=ProjectStatus.ACTIVE,
                      owner_id=people["owner"].id, project_manager_id=people["manager"].id)
    other_project = Project(name=f"Other Cost Project {suffix}", status=ProjectStatus.ACTIVE,
                            owner_id=people["owner"].id, project_manager_id=people["manager"].id)
    db.add_all([project, other_project])
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=people["engineer"].id, is_active=True))
    db.add(ProjectMember(project_id=other_project.id, user_id=people["outsider"].id, is_active=True))
    db.flush()

    claim = CostValidation(
        project_id=project.id, requested_by_id=people["manager"].id,
        material_name="Rebar", quantity=10, unit="ton", location="Site A",
        requested_cost=5000, status=CostValidationStatus.PENDING,
    )
    db.add(claim)
    db.flush()

    people["project"] = project
    people["other_project"] = other_project
    people["claim"] = claim
    user_ids = [person.id for person in people.values() if isinstance(person, User)]
    try:
        yield people
    finally:
        _purge(db, [project.id, other_project.id], user_ids)


def test_the_requesting_manager_can_read_their_own_claim(db, world):
    result = get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["manager"])
    assert result.id == world["claim"].id


def test_a_project_member_can_read_a_claim_on_their_project(db, world):
    result = get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["engineer"])
    assert result.id == world["claim"].id


def test_an_administrator_not_on_the_project_cannot_read_its_claims(db, world):
    with pytest.raises(HTTPException) as error:
        get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["admin"])
    assert error.value.status_code == 403


def test_an_administrator_on_the_project_can_read_its_claims(db, world):
    db.add(ProjectMember(project_id=world["project"].id, user_id=world["admin"].id, is_active=True))
    db.flush()
    result = get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["admin"])
    assert result.id == world["claim"].id


def test_office_leadership_can_read_any_claim(db, world):
    result = get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["director"])
    assert result.id == world["claim"].id


def test_the_client_sees_certified_claims_only(db, world):
    # The client pays what the consultant certifies; claims under review stay internal.
    with pytest.raises(HTTPException) as error:
        get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["owner"])
    assert error.value.status_code == 403
    assert get_cost_validations_by_project(world["project"].id, db=db, current_user=world["owner"]) == []
    assert list_cost_validations(project_id=world["project"].id, status=None, db=db, current_user=world["owner"]) == []

    world["claim"].status = CostValidationStatus.APPROVED
    world["claim"].certified_amount = 4800
    db.flush()
    assert get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["owner"]).id == world["claim"].id
    assert [c.id for c in get_cost_validations_by_project(world["project"].id, db=db, current_user=world["owner"])] == [world["claim"].id]


def test_nobody_reviews_a_claim_they_submitted(db, world):
    from app.api.cost_validations import review_cost_validation
    from app.schemas.cost_validation import CostValidationReview

    with pytest.raises(HTTPException) as error:
        review_cost_validation(
            world["claim"].id,
            CostValidationReview(status=CostValidationStatus.APPROVED, certified_amount=5000),
            db=db, current_user=world["manager"],
        )
    assert error.value.status_code == 403
    assert "you submitted" in error.value.detail


def test_an_unrelated_user_cannot_read_another_projects_claim_by_guessing_its_id(db, world):
    with pytest.raises(HTTPException) as error:
        get_cost_validation_by_id(world["claim"].id, db=db, current_user=world["outsider"])
    assert error.value.status_code == 403


def test_a_missing_claim_is_a_404_regardless_of_who_asks(db, world):
    with pytest.raises(HTTPException) as error:
        get_cost_validation_by_id(uuid4(), db=db, current_user=world["outsider"])
    assert error.value.status_code == 404
