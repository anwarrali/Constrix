from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID
from datetime import datetime
from app.models.enums import CostRiskLevel, CostValidationStatus
from app.schemas.user import CamelModel, UserOut

class CostValidationBase(CamelModel):
    material_name: str
    quantity: float
    unit: Optional[str] = None
    location: Optional[str] = None
    requested_cost: float
    certified_amount: Optional[float] = None
    planned_amount: Optional[float] = None
    previously_paid: float = 0
    cost_variance_percentage: Optional[float] = None
    status: CostValidationStatus = CostValidationStatus.PENDING
    market_price_min: Optional[float] = None
    market_price_max: Optional[float] = None
    risk_level: Optional[CostRiskLevel] = None
    ai_suggestion: Optional[str] = None
    review_notes: Optional[str] = None

class CostValidationCreate(CamelModel):
    project_id: UUID
    material_name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(gt=0)
    unit: Optional[str] = Field(default=None, max_length=30)
    location: Optional[str] = Field(default=None, max_length=255)
    requested_cost: float = Field(ge=0)
    planned_amount: Optional[float] = Field(default=None, gt=0)

class CostValidationReview(CamelModel):
    status: CostValidationStatus
    review_notes: Optional[str] = Field(default=None, max_length=4000)
    certified_amount: Optional[float] = Field(default=None, ge=0)

class CostValidationOut(CostValidationBase):
    id: UUID
    project_id: UUID
    requested_by_id: UUID
    reviewed_by_id: Optional[UUID] = None
    requested_by: Optional[UserOut] = None
    reviewed_by: Optional[UserOut] = None
    created_at: datetime
    updated_at: datetime
