import pytest
from fastapi import HTTPException

from app.api.cost_validations import (
    create_cost_validation, review_cost_validation, risk_for_variance, variance_percentage,
)
from app.models.enums import CostRiskLevel, CostValidationStatus
from app.models.project import Project
from app.schemas.cost_validation import CostValidationCreate, CostValidationReview
from tests.test_cost_validation_access import db, world  # noqa: F401  (fixtures)


def _spent(db, project_id) -> float:
    db.expire_all()
    return float(db.get(Project, project_id).budget_spent or 0)


def _review(db, world, claim_id, status, amount=None):
    return review_cost_validation(
        claim_id, CostValidationReview(status=status, certified_amount=amount),
        db=db, current_user=world["director"],
    )


def test_risk_bands_follow_the_overrun():
    assert variance_percentage(110, 100) == 10.0
    assert variance_percentage(100, None) is None
    assert risk_for_variance(-20) == CostRiskLevel.LOW
    assert risk_for_variance(5) == CostRiskLevel.LOW
    assert risk_for_variance(12) == CostRiskLevel.MEDIUM
    assert risk_for_variance(25) == CostRiskLevel.HIGH
    assert risk_for_variance(31) == CostRiskLevel.CRITICAL


def test_a_new_claim_carries_planned_amount_variance_and_risk(db, world):
    claim = create_cost_validation(
        CostValidationCreate(project_id=world["project"].id, material_name="Ready-mix C35",
                             quantity=120, unit="m3", requested_cost=12600, planned_amount=10000),
        db=db, current_user=world["director"],
    )
    assert float(claim.planned_amount) == 10000
    assert float(claim.cost_variance_percentage) == 26.0
    assert claim.risk_level == CostRiskLevel.HIGH


def test_spent_moves_once_and_follows_every_later_review(db, world):
    project_id = world["project"].id
    claim_id = world["claim"].id
    db.query(Project).filter(Project.id == project_id).update({"budget_spent": 1000})
    db.commit()

    _review(db, world, claim_id, CostValidationStatus.APPROVED, 5000)
    assert _spent(db, project_id) == 6000

    _review(db, world, claim_id, CostValidationStatus.APPROVED, 5000)
    assert _spent(db, project_id) == 6000

    _review(db, world, claim_id, CostValidationStatus.APPROVED, 4500)
    assert _spent(db, project_id) == 5500

    _review(db, world, claim_id, CostValidationStatus.REJECTED)
    assert _spent(db, project_id) == 1000


def test_certifying_records_variance_against_the_request_when_nothing_was_planned(db, world):
    reviewed = _review(db, world, world["claim"].id, CostValidationStatus.APPROVED, 5500)
    assert float(reviewed.cost_variance_percentage) == 10.0
    assert reviewed.risk_level == CostRiskLevel.MEDIUM


def test_a_review_cannot_put_a_claim_back_to_pending(db, world):
    with pytest.raises(HTTPException) as error:
        _review(db, world, world["claim"].id, CostValidationStatus.PENDING)
    assert error.value.status_code == 400
