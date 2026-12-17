from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Role(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "roles"
    __table_args__ = (
        Index("uq_roles_global_code", "code", unique=True,
              postgresql_where=text("organization_id IS NULL")),
        Index("uq_roles_org_code", "organization_id", "code", unique=True,
              postgresql_where=text("organization_id IS NOT NULL")),
        CheckConstraint("scope IN ('ORG','PROJECT','BOTH')", name="ck_roles_scope"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[str] = mapped_column(String(10), nullable=False, server_default="BOTH")
    is_internal_only: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true", index=True,
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )
    undeletable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )

    permissions: Mapped[list["RolePermission"]] = relationship(
        back_populates="role", cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Role id={self.id} code={self.code}>"


class RolePermission(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_code", name="uq_role_permission"),
        Index("ix_role_permission_lookup", "role_id", "allowed"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    permission_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )

    role: Mapped["Role"] = relationship(back_populates="permissions")


class Discipline(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "disciplines"
    __table_args__ = (
        Index("uq_disciplines_global_code", "code", unique=True,
              postgresql_where=text("organization_id IS NULL")),
        Index("uq_disciplines_org_code", "organization_id", "code", unique=True,
              postgresql_where=text("organization_id IS NOT NULL")),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ifc_disciplines: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]",
    )
    legacy_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )

    def __repr__(self) -> str:
        return f"<Discipline id={self.id} code={self.code}>"


class UserDiscipline(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "user_disciplines"
    __table_args__ = (
        UniqueConstraint("user_id", "discipline_id", name="uq_user_discipline"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    discipline_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("disciplines.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )

    discipline: Mapped["Discipline"] = relationship()


class OrganizationMembership(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "organization_id", name="uq_organization_membership"),
        Index("ix_org_membership_lookup", "user_id", "is_active"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=True, index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )
    job_title: Mapped[str | None] = mapped_column(String(120), nullable=True)

    role: Mapped["Role | None"] = relationship()


class ProjectParty(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "project_parties"
    __table_args__ = (
        UniqueConstraint("project_id", "display_name", "kind", name="uq_project_party_name"),
        Index("ix_project_party_project_kind", "project_id", "kind"),
        CheckConstraint(
            "kind IN ('CLIENT','MAIN_CONTRACTOR','SUBCONTRACTOR','CONSULTANT',"
            "'SUPPLIER','AUTHORITY','OTHER')",
            name="ck_project_party_kind",
        ),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_party_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_parties.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )
    contact_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true",
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )

    parent_party: Mapped["ProjectParty | None"] = relationship(remote_side="ProjectParty.id")

    def __repr__(self) -> str:
        return f"<ProjectParty id={self.id} kind={self.kind} name={self.display_name}>"


class ProjectMemberDiscipline(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "project_member_disciplines"
    __table_args__ = (
        UniqueConstraint(
            "project_member_id", "discipline_id", name="uq_project_member_discipline",
        ),
    )

    project_member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_members.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    discipline_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("disciplines.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )

    discipline: Mapped["Discipline"] = relationship()


class DocumentPartyShare(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "document_party_shares"
    __table_args__ = (
        UniqueConstraint("document_id", "party_id", name="uq_document_party_share"),
        Index("ix_document_party_share_party", "party_id", "document_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    party_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_parties.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    shared_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
