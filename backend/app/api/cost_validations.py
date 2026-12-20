from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid

from app.db.database import get_db
from app.models.user import User
from app.models.cost_validation import CostValidation
from app.models.project import Project
from app.schemas.cost_validation import CostValidationOut, CostValidationCreate, CostValidationReview
from app.core.deps import get_current_user, user_has_project_access, accessible_project_ids
from app.services.authorization import has_permission, require
from app.models.enums import CostRiskLevel, CostValidationStatus

router = APIRouter(prefix="/cost-validations", tags=["Cost Validations"])


def variance_percentage(amount: float, baseline: float | None) -> float | None:
    if not baseline:
        return None
    return round((float(amount) - float(baseline)) / float(baseline) * 100, 2)


def risk_for_variance(variance: float | None) -> CostRiskLevel | None:
    if variance is None:
        return None
    if variance <= 5:
        return CostRiskLevel.LOW
    if variance <= 15:
        return CostRiskLevel.MEDIUM
    if variance <= 30:
        return CostRiskLevel.HIGH
    return CostRiskLevel.CRITICAL


def _counted(status: CostValidationStatus, certified) -> float:
    return float(certified or 0) if status == CostValidationStatus.APPROVED else 0.0

def _reads_all_claims(db: Session, user: User, project_id: uuid.UUID) -> bool:
    return has_permission(db, user, "cost_validation.review", project_id) or has_permission(
        db, user, "project.edit", project_id
    )


def _reads_certified_claims(db: Session, user: User, project_id: uuid.UUID) -> bool:
    return has_permission(db, user, "client_portal.view", project_id)


def _visible_claims(db: Session, user: User, project_id: uuid.UUID, query):
    """Reviewers and project editors see every claim and a submitter sees their
    own. The client, who pays, sees what the consultant has certified, never a
    claim still under review. Everyone else sees none."""
    if _reads_all_claims(db, user, project_id):
        return query
    if has_permission(db, user, "cost_validation.submit", project_id):
        return query.filter(CostValidation.requested_by_id == user.id)
    if _reads_certified_claims(db, user, project_id):
        return query.filter(CostValidation.status == CostValidationStatus.APPROVED)
    return None


@router.get("", response_model=List[CostValidationOut])
def list_cost_validations(
    project_id: Optional[uuid.UUID] = None,
    status: Optional[CostValidationStatus] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(CostValidation)
    accessible_ids = accessible_project_ids(db, current_user)
    if accessible_ids is not None:
        query = query.filter(CostValidation.project_id.in_(accessible_ids))
    if project_id:
        query = query.filter(CostValidation.project_id == project_id)
    if status:
        query = query.filter(CostValidation.status == status)
    if project_id:
        visible = _visible_claims(db, current_user, project_id, query)
        return visible.all() if visible is not None else []
    rows = query.all()
    allowed: dict[uuid.UUID, str] = {}
    result = []
    for row in rows:
        if row.project_id not in allowed:
            allowed[row.project_id] = (
                "all" if _reads_all_claims(db, current_user, row.project_id)
                else "own" if has_permission(db, current_user, "cost_validation.submit", row.project_id)
                else "certified" if _reads_certified_claims(db, current_user, row.project_id)
                else "none"
            )
        scope = allowed[row.project_id]
        if (
            scope == "all"
            or (scope == "own" and row.requested_by_id == current_user.id)
            or (scope == "certified" and row.status == CostValidationStatus.APPROVED)
        ):
            result.append(row)
    return result

@router.get("/project/{project_id}", response_model=List[CostValidationOut])
def get_cost_validations_by_project(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if not user_has_project_access(db, current_user, project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    visible = _visible_claims(
        db, current_user, project_id, db.query(CostValidation).filter(CostValidation.project_id == project_id)
    )
    if visible is None:
        raise HTTPException(status_code=403, detail="You do not have permission to view cost claims")
    return visible.all()

@router.get("/{validation_id}", response_model=CostValidationOut)
def get_cost_validation_by_id(
    validation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    val = db.query(CostValidation).filter(CostValidation.id == validation_id).first()
    if not val:
        raise HTTPException(status_code=404, detail="Cost validation request not found")
    if not user_has_project_access(db, current_user, val.project_id):
        raise HTTPException(status_code=403, detail="You do not have access to this project")
    certified_for_client = val.status == CostValidationStatus.APPROVED and _reads_certified_claims(
        db, current_user, val.project_id
    )
    if (
        not _reads_all_claims(db, current_user, val.project_id)
        and val.requested_by_id != current_user.id
        and not certified_for_client
    ):
        raise HTTPException(status_code=403, detail="You do not have permission to view this cost claim")
    return val

@router.post("", response_model=CostValidationOut)
def create_cost_validation(
    val_data: CostValidationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == val_data.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not has_permission(db, current_user, "cost_validation.submit", val_data.project_id):
        require(db, current_user, "project.edit", val_data.project_id)
        
    variance = variance_percentage(val_data.requested_cost, val_data.planned_amount)
    new_val = CostValidation(
        project_id=val_data.project_id,
        requested_by_id=current_user.id,
        material_name=val_data.material_name,
        quantity=val_data.quantity,
        unit=val_data.unit,
        location=val_data.location,
        requested_cost=val_data.requested_cost,
        planned_amount=val_data.planned_amount,
        cost_variance_percentage=variance,
        market_price_min=None,
        market_price_max=None,
        risk_level=risk_for_variance(variance),
        ai_suggestion=None,
        status=CostValidationStatus.PENDING
    )
    
    db.add(new_val)
    db.commit()
    db.refresh(new_val)
    return new_val

@router.post("/{validation_id}/review", response_model=CostValidationOut)
def review_cost_validation(
    validation_id: uuid.UUID,
    review_data: CostValidationReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    val = db.query(CostValidation).filter(CostValidation.id == validation_id).first()
    if not val:
        raise HTTPException(status_code=404, detail="Cost validation request not found")
        
    if not has_permission(
        db, current_user, "cost_validation.review", val.project_id
    ) or not user_has_project_access(db, current_user, val.project_id):
        raise HTTPException(status_code=403, detail="Only an assigned consultant can certify payment claims")
    if val.requested_by_id == current_user.id:
        raise HTTPException(status_code=403, detail="You cannot review a cost claim you submitted")
    if review_data.status == CostValidationStatus.APPROVED and review_data.certified_amount is None:
        raise HTTPException(status_code=400, detail="certifiedAmount is required when approving a claim")
    if review_data.status == CostValidationStatus.PENDING:
        raise HTTPException(status_code=400, detail="A review must approve, reject or ask for more information")

    project = db.query(Project).filter(Project.id == val.project_id).with_for_update().first()
    val = db.query(CostValidation).filter(CostValidation.id == validation_id).with_for_update().first()
    before = _counted(val.status, val.certified_amount)

    val.status = review_data.status
    val.review_notes = review_data.review_notes
    val.reviewed_by_id = current_user.id
    val.certified_amount = review_data.certified_amount
    if review_data.certified_amount is not None:
        val.cost_variance_percentage = variance_percentage(
            review_data.certified_amount, val.planned_amount or val.requested_cost)
        val.risk_level = risk_for_variance(val.cost_variance_percentage)

    after = _counted(val.status, val.certified_amount)
    if project is not None and after != before:
        project.budget_spent = round(float(project.budget_spent or 0) + after - before, 2)

    db.commit()
    db.refresh(val)
    return val

@router.delete("/{validation_id}")
def delete_cost_validation(validation_id: uuid.UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    val = db.get(CostValidation, validation_id)
    if not val:
        raise HTTPException(status_code=404, detail="Cost validation request not found")
    if val.requested_by_id != current_user.id or val.status not in {CostValidationStatus.PENDING, CostValidationStatus.REJECTED}:
        raise HTTPException(status_code=403, detail="Only the requester can delete a pending or rejected claim")
    db.delete(val); db.commit()
    return {"message": "Cost claim deleted"}
