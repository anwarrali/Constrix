from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.enums import UserStatus
from app.models.project import Project, ProjectMember
from app.models.rbac import Discipline
from app.models.user import User
from app.services import rbac, work_scope
from app.services.authorization import has_permission

ACT_ON_FINDINGS = "ai.review_insight"


@dataclass(frozen=True)
class Recipients:
    user_ids: set[uuid.UUID] = field(default_factory=set)
    reasons: dict[uuid.UUID, str] = field(default_factory=dict)

    def as_json(self) -> dict:
        return {
            "count": len(self.user_ids),
            "reasons": {str(key): value for key, value in self.reasons.items()},
        }


def _finding_discipline_codes(db: Session, insight) -> set[str]:
    affected = insight.affected_json or {}
    raw: set[str] = set()
    for key in ("disciplines", "discipline", "affectedDisciplines"):
        value = affected.get(key)
        if isinstance(value, str):
            raw.add(value)
        elif isinstance(value, (list, tuple, set)):
            raw.update(str(item) for item in value)
    if not raw:
        return set()

    lowered = {item.strip().lower() for item in raw if item}
    upper = {item.strip().upper() for item in raw if item}
    codes = set()
    for discipline in db.query(Discipline).all():
        if discipline.code in lowered:
            codes.add(discipline.code)
            continue
        if upper & {str(name).upper() for name in (discipline.ifc_disciplines or [])}:
            codes.add(discipline.code)
    return codes


def resolve(db: Session, *, project_id: uuid.UUID, insight, principal: User) -> Recipients:
    recipients = Recipients()

    def add(user_id: uuid.UUID, reason: str) -> None:
        from app.services.insight_access import can_read_insight
        person = db.get(User, user_id)
        if person is None or not can_read_insight(db,person,insight):
            return
        if user_id not in recipients.user_ids:
            recipients.user_ids.add(user_id)
            recipients.reasons[user_id] = reason

    add(principal.id, "accountable for this project")

    project = db.get(Project, project_id)
    if project is None:
        return recipients

    codes = _finding_discipline_codes(db, insight)

    members = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.is_active.is_(True),
    ).all()

    for member in members:
        if member.user_id in recipients.user_ids:
            continue
        person = db.get(User, member.user_id)
        if person is None or person.status != UserStatus.ACTIVE:
            continue

        if rbac.is_external_participant(db, person, project_id):
            continue

        if not has_permission(db, person, ACT_ON_FINDINGS, project_id):
            continue

        held = rbac.discipline_codes(
            rbac.disciplines_for_member(db, member.user_id, project_id)
        )

        if codes:
            if held & codes:
                add(member.user_id, f"covers {', '.join(sorted(held & codes))}")
            elif member.is_site_engineer and not held:
                add(member.user_id, "carries site responsibility")
            continue

        if member.is_site_engineer:
            add(member.user_id, "carries site responsibility")
        elif work_scope.sees_all_tasks(db, person, project_id):
            add(member.user_id, "runs this project")

    return recipients
