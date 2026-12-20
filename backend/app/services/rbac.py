from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.permission_catalogue import BY_CODE, CATALOGUE
from app.core.role_templates import (
    DISCIPLINES,
    LEGACY_CONSULTANT_TEMPLATE,
    PARTY_CLIENT,
    TEMPLATES,
    RoleTemplate,
    discipline_code_for_legacy,
)
from app.models.company import Company
from app.models.enums import UserStatus
from app.models.project import ProjectMember
from app.models.rbac import (
    Discipline,
    OrganizationMembership,
    ProjectMemberDiscipline,
    ProjectParty,
    Role,
    RolePermission,
    UserDiscipline,
)
from app.models.user import User

NON_PROJECT_SCOPED: frozenset[str] = frozenset(
    item.code for item in CATALOGUE if not item.project_scoped
)

ADMIN_LOCKED: frozenset[str] = frozenset(
    item.code for item in CATALOGUE if item.admin_locked
)

OFFICE_ONLY: frozenset[str] = frozenset(
    item.code for item in CATALOGUE if item.office_only
)

NEVER_EXTERNAL: frozenset[str] = frozenset(
    item.code for item in CATALOGUE if item.never_external
)


class UnmigratedUser(RuntimeError):
    pass


def get_role(db: Session, role_id: uuid.UUID | None) -> Role | None:
    if role_id is None:
        return None
    return db.get(Role, role_id)


def role_by_code(db: Session, code: str, organization_id: uuid.UUID | None = None) -> Role | None:
    query = db.query(Role).filter(Role.code == code)
    if organization_id is not None:
        own = query.filter(Role.organization_id == organization_id).first()
        if own is not None:
            return own
    return query.filter(Role.organization_id.is_(None)).first()


def office_role_id(db: Session, user: User, role_id: uuid.UUID | None) -> uuid.UUID | None:
    if role_id is None:
        return None
    cache = user.__dict__.setdefault("_office_role_ids", {})
    if role_id in cache:
        return cache[role_id]
    resolved = role_id
    role = get_role(db, role_id)
    if role is not None and role.organization_id is None:
        office_id = user.company_id or db.query(Company.id).filter(Company.is_tenant.is_(True)).scalar()
        if office_id is not None:
            own = db.query(Role.id).filter(
                Role.code == role.code, Role.organization_id == office_id,
            ).scalar()
            if own is not None:
                resolved = own
    cache[role_id] = resolved
    return resolved


def role_permission_codes(db: Session, role_id: uuid.UUID | None) -> set[str]:
    if role_id is None:
        return set()
    rows = db.query(RolePermission).filter(
        RolePermission.role_id == role_id, RolePermission.allowed.is_(True),
    ).all()
    return {row.permission_code for row in rows if row.permission_code in BY_CODE}


def set_role_permission(
    db: Session, *, role: Role, code: str, allowed: bool | None
) -> None:
    row = db.query(RolePermission).filter(
        RolePermission.role_id == role.id, RolePermission.permission_code == code,
    ).first()
    if allowed is None:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(RolePermission(role_id=role.id, permission_code=code, allowed=allowed))
    else:
        row.allowed = allowed


@dataclass(frozen=True)
class MembershipContext:
    member: ProjectMember | None
    party: ProjectParty | None

    @property
    def is_member(self) -> bool:
        return self.member is not None

    @property
    def is_external(self) -> bool:
        return self.party is not None

    @property
    def is_site_engineer(self) -> bool:
        return bool(self.member and self.member.is_site_engineer)


def membership_context(
    db: Session, user_id: uuid.UUID, project_id: uuid.UUID | None
) -> MembershipContext:
    if project_id is None:
        return MembershipContext(None, None)
    member = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id,
        ProjectMember.is_active.is_(True),
    ).first()
    if member is None:
        return MembershipContext(None, None)
    party = db.get(ProjectParty, member.party_id) if member.party_id else None
    return MembershipContext(member, party)


def is_external_participant(db: Session, user: User, project_id: uuid.UUID | None) -> bool:
    if project_id is not None and membership_context(db, user.id, project_id).is_external:
        return True
    if user.org_role_id is None:
        return True
    return not bool(user.is_internal)


EXTERNAL_REVIEWER_ROLE = "external_reviewer"


def holds_external_reviewer_role(db: Session, user: User, project_id: uuid.UUID | None = None) -> bool:
    roles = [get_role(db, user.org_role_id)]
    if project_id is not None:
        member = membership_context(db, user.id, project_id).member
        roles.append(get_role(db, getattr(member, "project_role_id", None)))
    return any(getattr(role, "code", None) == EXTERNAL_REVIEWER_ROLE for role in roles)


def is_named_external_reviewer(db: Session, user: User, project_id: uuid.UUID | None) -> bool:
    """An outside consultant the project has named as one of its reviewers."""
    if project_id is None or not holds_external_reviewer_role(db, user, project_id):
        return False
    from app.models.project import ProjectConsultantReviewer
    return db.query(ProjectConsultantReviewer.id).filter(
        ProjectConsultantReviewer.project_id == project_id,
        ProjectConsultantReviewer.user_id == user.id,
    ).first() is not None


def holds_office_admin_role(db: Session, user: User) -> bool:
    return bool(getattr(get_role(db, user.org_role_id), "undeletable", False))


def is_client_participant(db: Session, user: User, project_id: uuid.UUID | None) -> bool:
    if project_id is not None:
        context = membership_context(db, user.id, project_id)
        if context.is_external and context.party is not None:
            return context.party.kind == PARTY_CLIENT
        if context.member is not None:
            return False
    return False


def _archived_role_ids(db: Session):
    return db.query(Role.id).filter(Role.is_archived.is_(True)).scalar_subquery()


def staffable_filter(db: Session):
    return and_(
        User.status == UserStatus.ACTIVE,
        ~User.org_role_id.in_(_archived_role_ids(db)),
    )


def is_staffable(db: Session, user: User) -> bool:
    if user.status != UserStatus.ACTIVE:
        return False
    role = get_role(db, user.org_role_id)
    return bool(role is not None and not role.is_archived)


def resolved_permissions(
    db: Session, user: User, project_id: uuid.UUID | None = None
) -> set[str]:
    if user.org_role_id is None:
        raise UnmigratedUser(f"User {user.id} has no org_role_id")
    granted = role_permission_codes(db, office_role_id(db, user, user.org_role_id))

    context = membership_context(db, user.id, project_id)
    if context.member is not None and context.member.project_role_id is not None:
        granted |= role_permission_codes(db, office_role_id(db, user, context.member.project_role_id))

    if context.is_external or (user.org_role_id is not None and not user.is_internal):
        keeps_review = "task.review" in granted and is_named_external_reviewer(db, user, project_id)
        granted -= NON_PROJECT_SCOPED
        granted -= OFFICE_ONLY
        if keeps_review:
            granted.add("task.review")

    role = get_role(db, user.org_role_id)
    if role is not None and role.undeletable:
        granted |= ADMIN_LOCKED

    return granted


def disciplines_for_user(db: Session, user_id: uuid.UUID) -> list[Discipline]:
    rows = db.query(UserDiscipline).filter(UserDiscipline.user_id == user_id).all()
    held = [row.discipline for row in rows if row.discipline is not None]
    if held:
        return held

    from app.models.user import EngineerProfile

    profile = db.query(EngineerProfile).filter(
        EngineerProfile.user_id == user_id
    ).first()
    if profile is None or profile.discipline is None:
        return []
    legacy = db.query(Discipline).filter(
        Discipline.legacy_code == profile.discipline.value,
        Discipline.organization_id.is_(None),
    ).first()
    return [legacy] if legacy is not None else []


def disciplines_for_member(
    db: Session, user_id: uuid.UUID, project_id: uuid.UUID
) -> list[Discipline]:
    context = membership_context(db, user_id, project_id)
    if context.member is not None:
        rows = db.query(ProjectMemberDiscipline).filter(
            ProjectMemberDiscipline.project_member_id == context.member.id,
        ).all()
        chosen = [row.discipline for row in rows if row.discipline is not None]
        if chosen:
            return chosen
    return disciplines_for_user(db, user_id)


def discipline_codes(disciplines: list[Discipline]) -> set[str]:
    return {item.code for item in disciplines}


def ifc_discipline_names(disciplines: list[Discipline]) -> set[str]:
    names: set[str] = set()
    for item in disciplines:
        names.update(str(value).upper() for value in (item.ifc_disciplines or []))
    return names


def seed_disciplines(db: Session) -> dict[str, Discipline]:
    existing = {
        row.code: row
        for row in db.query(Discipline).filter(Discipline.organization_id.is_(None)).all()
    }
    for template in DISCIPLINES:
        row = existing.get(template.code)
        if row is None:
            row = Discipline(
                organization_id=None,
                code=template.code,
                name_en=template.name_en,
                name_ar=template.name_ar,
                ifc_disciplines=list(template.ifc_disciplines),
                legacy_code=template.legacy_code,
                rank=template.rank,
            )
            db.add(row)
            existing[template.code] = row
        else:
            row.ifc_disciplines = list(template.ifc_disciplines)
            row.legacy_code = template.legacy_code
    db.flush()
    return existing


def seed_roles(
    db: Session,
    *,
    organization_id: uuid.UUID | None = None,
    include_legacy_consultant: bool = False,
    role_overrides: dict[str, dict[str, bool]] | None = None,
) -> dict[str, Role]:
    overrides = role_overrides or {}
    templates: list[RoleTemplate] = [*TEMPLATES, LEGACY_CONSULTANT_TEMPLATE]

    query = db.query(Role)
    query = (
        query.filter(Role.organization_id == organization_id)
        if organization_id is not None
        else query.filter(Role.organization_id.is_(None))
    )
    existing = {row.code: row for row in query.all()}

    result: dict[str, Role] = {}
    for template in templates:
        role = existing.get(template.code)
        if role is None:
            role = Role(
                organization_id=organization_id,
                code=template.code,
                name_en=template.name_en,
                name_ar=template.name_ar,
                description=template.description,
                scope=template.scope,
                is_internal_only=template.is_internal_only,
                is_system=True,
                undeletable=template.undeletable,
                rank=template.rank,
                is_archived=template.is_archived,
            )
            db.add(role)
            db.flush()
        result[template.code] = role

        codes = template.permissions()
        for code, allowed in overrides.get(template.code, {}).items():
            if code not in BY_CODE:
                continue
            codes.add(code) if allowed else codes.discard(code)

        held = {
            row.permission_code: row
            for row in db.query(RolePermission).filter(
                RolePermission.role_id == role.id
            ).all()
        }
        for code in codes:
            row = held.get(code)
            if row is None:
                db.add(RolePermission(role_id=role.id, permission_code=code, allowed=True))
            else:
                row.allowed = True
    db.flush()
    return result


def seed_fresh_database(db: Session) -> bool:
    has_roles = db.query(Role.id).filter(Role.organization_id.is_(None)).first() is not None
    has_accounts = db.query(User.id).first() is not None
    if has_roles or has_accounts:
        return False
    seed_disciplines(db)
    seed_roles(db)
    return True


def ensure_tenant_organization(db: Session, *, name: str | None = None) -> Company:
    tenant = db.query(Company).filter(Company.is_tenant.is_(True)).first()
    if tenant is not None:
        return tenant

    admin = (
        db.query(User)
        .join(Role, Role.id == User.org_role_id)
        .filter(Role.undeletable.is_(True), User.company_id.isnot(None))
        .order_by(User.created_at.asc())
        .first()
    )
    if admin is not None:
        tenant = db.get(Company, admin.company_id)
        if tenant is not None:
            tenant.is_tenant = True
            tenant.kind = "CONSULTING_OFFICE"
            db.flush()
            return tenant

    tenant = Company(
        name=name or "Consulting Office",
        kind="CONSULTING_OFFICE",
        is_tenant=True,
        is_active=True,
    )
    db.add(tenant)
    db.flush()
    return tenant


def apply_org_role(user: User, role: Role) -> None:
    user.org_role_id = role.id
    user.is_internal = bool(role.is_internal_only)


def assign_org_role(
    db: Session, *, user: User, role: Role, organization_id: uuid.UUID,
    job_title: str | None = None,
) -> OrganizationMembership:
    apply_org_role(user, role)
    membership = db.query(OrganizationMembership).filter(
        OrganizationMembership.user_id == user.id,
        OrganizationMembership.organization_id == organization_id,
    ).first()
    if membership is None:
        membership = OrganizationMembership(
            user_id=user.id, organization_id=organization_id, role_id=role.id,
            job_title=job_title,
        )
        db.add(membership)
    else:
        membership.role_id = role.id
        membership.is_active = True
        if job_title is not None:
            membership.job_title = job_title
    db.flush()
    return membership


def set_user_disciplines(
    db: Session, *, user: User, discipline_ids: list[uuid.UUID], primary_id: uuid.UUID | None = None
) -> None:
    wanted = set(discipline_ids)
    for row in db.query(UserDiscipline).filter(UserDiscipline.user_id == user.id).all():
        if row.discipline_id not in wanted:
            db.delete(row)
        else:
            row.is_primary = row.discipline_id == primary_id
            wanted.discard(row.discipline_id)
    for discipline_id in wanted:
        db.add(UserDiscipline(
            user_id=user.id, discipline_id=discipline_id,
            is_primary=discipline_id == primary_id,
        ))
    db.flush()


def resolve_discipline(
    db: Session, value: str | None, organization_id: uuid.UUID | None = None
) -> Discipline | None:
    if not value:
        return None
    code = discipline_code_for_legacy(value) or value.strip().lower().replace(" ", "_")
    query = db.query(Discipline).filter(
        Discipline.code == code,
        or_(
            Discipline.organization_id.is_(None),
            Discipline.organization_id == organization_id,
        ) if organization_id is not None else Discipline.organization_id.is_(None),
    )
    return query.order_by(Discipline.organization_id.nullslast()).first()


def apply_template_role(db: Session, user: User, code: str) -> Role | None:
    role = role_by_code(db, code, user.company_id)
    if role is not None:
        apply_org_role(user, role)
    return role


def role_label_for(db: Session, user: User) -> str:
    role = get_role(db, getattr(user, "org_role_id", None))
    return role.name_en if role is not None else "unknown"


def role_code(db: Session, user: User) -> str | None:
    role = get_role(db, getattr(user, "org_role_id", None))
    return role.code if role is not None else None


def member_role_code(db: Session, member) -> str | None:
    role = get_role(db, getattr(member, "project_role_id", None))
    if role is None and getattr(member, "user", None) is not None:
        role = get_role(db, member.user.org_role_id)
    return role.code if role is not None else None
