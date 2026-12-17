from pydantic import BaseModel, EmailStr, Field, ConfigDict
from pydantic.alias_generators import to_camel
from typing import Optional
from uuid import UUID
from datetime import datetime
from app.models.enums import UserStatus, EngineerDiscipline

class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True
    )

class EngineerProfileBase(CamelModel):
    discipline: EngineerDiscipline
    license_number: Optional[str] = None
    years_of_experience: Optional[int] = None
    employee_id: Optional[str] = None
    can_act_as_project_manager: bool = False

class EngineerProfileCreate(EngineerProfileBase):
    pass

class EngineerProfileOut(EngineerProfileBase):
    id: UUID
    user_id: UUID
    created_at: datetime
    updated_at: datetime

class UserBase(CamelModel):
    email: EmailStr
    full_name: str
    phone_number: Optional[str] = None
    avatar_url: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    notify_by_email: bool = True
    notify_by_telegram: bool = False
    must_change_password: bool = False
    invitation_accepted: bool = False
    organization: Optional[str] = None

class UserUpdate(CamelModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    avatar_url: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    notify_by_email: Optional[bool] = None
    notify_by_telegram: Optional[bool] = None
    engineer_profile: Optional[EngineerProfileCreate] = None


class UserAdminUpdate(CamelModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    org_role_id: Optional[UUID] = None
    discipline_ids: Optional[list[UUID]] = None
    status: Optional[UserStatus] = None
    organization: Optional[str] = None
    engineer_profile: Optional[EngineerProfileCreate] = None

class OrgRoleOut(CamelModel):
    id: UUID
    code: str
    name_en: str
    name_ar: Optional[str] = None
    is_internal_only: bool


class UserDisciplineOut(CamelModel):
    id: UUID
    code: str
    name_en: str
    name_ar: Optional[str] = None


class UserOut(UserBase):
    id: UUID
    status: UserStatus
    is_email_verified: bool
    is_superuser: bool
    last_login_at: Optional[str] = None
    engineer_profile: Optional[EngineerProfileOut] = None
    org_role: Optional[OrgRoleOut] = None
    disciplines: list[UserDisciplineOut] = Field(default_factory=list)
    is_internal: Optional[bool] = None
    created_at: datetime
    updated_at: datetime

class ChangePasswordRequest(CamelModel):
    current_password: str
    new_password: str

class UserCreateByAdmin(CamelModel):
    email: EmailStr
    full_name: str
    password: str = Field(..., min_length=8, max_length=128)
    org_role_id: UUID
    discipline_ids: list[UUID] = Field(default_factory=list)
    phone_number: Optional[str] = None
    organization: Optional[str] = None
    engineer_profile: Optional[EngineerProfileCreate] = None


class UserCreateResponse(UserOut):
    temporary_password: Optional[str] = None
