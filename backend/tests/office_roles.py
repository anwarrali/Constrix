from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.user import User
from app.services import rbac


def with_office_role(db: Session, user: User, role: str) -> User:
    assigned = rbac.apply_template_role(db, user, role)
    assert assigned is not None, (
        f"No seeded office role {role!r}. Seed the role templates "
        "(rbac.seed_roles) before creating this account."
    )
    return user
