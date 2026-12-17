from uuid import UUID

from pydantic import Field

from app.schemas.user import CamelModel


class PermissionOut(CamelModel):
    code: str
    group: str
    label: str
    description: str
    project_scoped: bool
    admin_locked: bool
    office_only: bool = False
    never_external: bool = False
    prerequisite: str | None = None
    scope_note: str | None = None


class UserPermissionUpdate(CamelModel):
    permission_code: str = Field(max_length=80)
    allowed: bool | None = None
    project_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=500)


class UserPermissionOverrideOut(CamelModel):
    id: UUID
    user_id: UUID
    project_id: UUID | None = None
    permission_code: str
    allowed: bool
    reason: str | None = None


class PermissionDecisionOut(CamelModel):
    code: str
    held: bool
    reason: str
    role_grants: bool
    override: bool | None = None


class UserPermissionSummary(CamelModel):
    user_id: UUID
    full_name: str
    email: str
    role_code: str | None = None
    role_name: str | None = None
    governing_role_id: UUID | None = None
    governing_role_name: str | None = None
    governed_by_office_copy: bool = False
    status: str
    project_id: UUID | None = None
    effective_permissions: list[str]
    overrides: list[UserPermissionOverrideOut]
    decisions: list[PermissionDecisionOut] = Field(default_factory=list)


class ConsultantScopeUpdate(CamelModel):
    project_id: UUID
    consultant_user_id: UUID
    engineer_user_ids: list[UUID] = Field(default_factory=list, max_length=200)


class ConsultantScopeOut(CamelModel):
    project_id: UUID
    consultant_user_id: UUID
    consultant_name: str
    approval_mode: str
    disciplines: list[str | None]
    engineer_user_ids: list[UUID]
