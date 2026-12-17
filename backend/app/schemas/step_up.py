from datetime import datetime
from typing import Optional

from pydantic import Field

from app.schemas.user import CamelModel


class StepUpPurposeOut(CamelModel):
    code: str
    label: str


class StepUpRequest(CamelModel):
    purpose: str = Field(max_length=60)


class StepUpChallengeOut(CamelModel):
    purpose: str
    label: str
    expires_at: datetime
    max_attempts: int
    resend_after_seconds: int
    delivered: bool
    dev_code: Optional[str] = None


class StepUpVerifyRequest(CamelModel):
    purpose: str = Field(max_length=60)
    code: str = Field(min_length=4, max_length=12)


class StepUpVerifyOut(CamelModel):
    purpose: str
    verified: bool
    expires_at: datetime
