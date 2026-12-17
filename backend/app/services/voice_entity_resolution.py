from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.enums import IssueStatus
from app.models.issue import Issue
from app.models.project import Project, ProjectConsultantReviewer, ProjectMember
from app.models.rbac import ProjectParty, Role
from app.models.user import User
from app.services.voice_task_matcher import (
    CANDIDATE_THRESHOLD,
    MAX_CANDIDATES,
    normalize,
    task_position,
)

ISSUE_MATCH_THRESHOLD = 0.34


@dataclass(frozen=True)
class Person:
    user_id: UUID
    name: str
    role: str

    def as_option(self) -> dict:
        return {"value": str(self.user_id), "label": self.name, "role": self.role}


def project_people(db: Session, *, project_id, exclude_user_id=None) -> list[Person]:
    members = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.is_active == True,  # noqa: E712
    ).all()
    project = db.get(Project, project_id)
    reviewers = _reviewer_ids(db, project_id)
    people: list[Person] = []
    for member in members:
        if exclude_user_id is not None and member.user_id == exclude_user_id:
            continue
        person = db.get(User, member.user_id)
        if person is None:
            continue
        people.append(Person(
            person.id, person.full_name or "",
            part_in_project(db, project, member, person, reviewers),
        ))
    return sorted(people, key=lambda item: item.name)


def _reviewer_ids(db: Session, project_id) -> set:
    return {
        user_id for (user_id,) in db.query(ProjectConsultantReviewer.user_id).filter(
            ProjectConsultantReviewer.project_id == project_id
        ).all()
    }


def part_in_project(db: Session, project, member: ProjectMember, person: User, reviewers: set) -> str:
    words: list[str] = []
    if project is not None and person.id == project.project_manager_id:
        words.append("project_manager")
    if project is not None and person.id == project.owner_id:
        words.append("owner")
    party = db.get(ProjectParty, member.party_id) if member.party_id else None
    if party is not None:
        if party.kind == "CLIENT":
            words.append("owner")
        elif party.kind in {"MAIN_CONTRACTOR", "SUBCONTRACTOR"}:
            words.append("contractor")
    if person.id in reviewers:
        words.append("consultant")
    for role_id in (person.org_role_id, member.project_role_id):
        role = db.get(Role, role_id) if role_id else None
        if role is not None and role.code not in words:
            words.append(role.code)
    return " ".join(dict.fromkeys(words))


def project_owner(db: Session, project_id) -> Person | None:
    project = db.get(Project, project_id)
    if not project or not project.owner_id:
        return None
    person = db.get(User, project.owner_id)
    if person is None:
        return None
    return Person(person.id, person.full_name or "", "owner")


_ROLE_WORDS: dict[str, tuple[str, ...]] = {
    "owner": ("مالك", "صاحب المشروع", "صاحب المشرو", "owner", "client"),
    "project_manager": ("مدير", "manager", "pm"),
    "engineer": ("مهندس", "engineer"),
    "consultant": ("استشار", "consultant", "reviewer"),
    "contractor": ("مقاول", "contractor"),
}


def match_people(spoken: str, people: list[Person]) -> list[Person]:
    text = normalize(spoken)
    if not text:
        return []
    try:
        chosen = UUID(spoken.strip())
    except ValueError:
        chosen = None
    if chosen is not None:
        return [person for person in people if person.user_id == chosen]

    spoken_tokens = [token for token in text.split() if len(token) > 2]
    scored = [
        (person, _name_overlap(spoken_tokens, text, person)) for person in people
    ]
    best = max((score for _, score in scored), default=0)
    if best:
        return [person for person, score in scored if score == best]
    for role, words in _ROLE_WORDS.items():
        if any(word in text for word in words):
            matched = [person for person in people if role in person.role]
            if matched:
                return matched
    return []


def _name_overlap(spoken_tokens: list[str], text: str, person: Person) -> int:
    normalized = normalize(person.name)
    if not normalized:
        return 0
    matched = 0
    for name_token in normalized.split():
        if len(name_token) < 3:
            continue
        if any(
            spoken == name_token or spoken.endswith(name_token)
            for spoken in spoken_tokens
        ):
            matched += 1
    return matched


_NOT_A_PERSON: frozenset[str] = frozenset({
    "مهمه", "المهمه", "مهام", "المهام", "مشروع", "المشروع", "تقرير", "التقرير",
    "مشكله", "المشكله", "موقع", "الموقع", "شغل", "الشغل", "عمل", "العمل",
    "فريق", "الفريق", "مراجعه", "المراجعه", "يوم", "اليوم", "بكرا", "بكره",
    "تاريخ", "التاريخ", "موعد", "الموعد", "نسبه", "النسبه", "حاله", "الحاله",
    "كل", "الكل", "هاي", "هذا", "هذه", "هيك", "حتى", "لانه", "لان",
})

_LAM_WORDS: frozenset[str] = frozenset({
    "لازم", "لسه", "لسا", "لهيك", "لحتى", "لحد", "لكن", "لكنه", "لما", "لو",
    "لانه", "لان", "لغايه", "لعند", "لوحده", "للاسف", "لهلا", "ليش", "لهذا",
})

_NAME_TOKEN = re.compile(r"^(?:[ء-ي]{3,}|[A-Za-z]{2,})$")

_MAX_NAME_WORDS = 2


def named_person_reference(spoken: str | None) -> str | None:
    if not spoken:
        return None
    tokens = [token for token in re.split(r"[\s،,.؟?!:؛;]+", spoken.strip()) if token]
    for index, token in enumerate(tokens):
        candidate: str | None = None
        if normalize(token) in _LAM_WORDS:
            continue
        if token.startswith("لل") and len(token) > 3:
            candidate = "ال" + token[2:]
        elif token.startswith("ل") and len(token) > 3:
            candidate = token[1:]
        elif token.casefold() in {"to", "for", "الى", "إلى"}:
            following = tokens[index + 1: index + 1 + _MAX_NAME_WORDS]
            candidate = following[0] if following else None
            if candidate is not None:
                parts = [
                    part for part in following
                    if _NAME_TOKEN.match(part)
                    and normalize(part) not in _NOT_A_PERSON
                ]
                return " ".join(parts[:_MAX_NAME_WORDS]) or None
        if candidate is None or not _NAME_TOKEN.match(candidate):
            continue
        if normalize(candidate) in _NOT_A_PERSON:
            continue
        parts = [candidate]
        for extra in tokens[index + 1: index + _MAX_NAME_WORDS]:
            if _NAME_TOKEN.match(extra) and normalize(extra) not in _NOT_A_PERSON:
                parts.append(extra)
        return " ".join(parts[:_MAX_NAME_WORDS])
    return None


def assignable_people(db: Session, *, project_id) -> list[Person]:
    from app.services.task_assignment import assignee_refusal

    members = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.is_active == True,  # noqa: E712
    ).all()
    project = db.get(Project, project_id)
    reviewers = _reviewer_ids(db, project_id)
    people: list[Person] = []
    for member in members:
        person = db.get(User, member.user_id)
        if assignee_refusal(db, project_id, member, person):
            continue
        people.append(Person(
            person.id, person.full_name or "",
            part_in_project(db, project, member, person, reviewers),
        ))
    return sorted(people, key=lambda item: item.name)


def resolve_recipients(
    db: Session,
    *,
    project_id,
    speaker_id,
    spoken: str,
    include_owner: bool = True,
) -> list[Person]:
    people = project_people(db, project_id=project_id, exclude_user_id=speaker_id)
    owner = project_owner(db, project_id) if include_owner else None
    if owner is not None and owner.user_id != speaker_id and any(
        word in normalize(spoken) for word in _ROLE_WORDS["owner"]
    ):
        return [owner]
    if owner is not None and owner.user_id != speaker_id:
        if not any(person.user_id == owner.user_id for person in people):
            people = [*people, owner]
        elif any(word in normalize(spoken) for word in _ROLE_WORDS["owner"]):
            people = [
                Person(person.user_id, person.name, "owner")
                if person.user_id == owner.user_id else person
                for person in people
            ]
    return match_people(spoken, people)


def authorized_issues(db: Session, *, project_id, limit: int = 50) -> list[Issue]:
    return db.query(Issue).filter(
        Issue.project_id == project_id
    ).order_by(
        Issue.status.in_([IssueStatus.RESOLVED, IssueStatus.CLOSED]),
        Issue.created_at.desc(),
    ).limit(limit).all()


@dataclass(frozen=True)
class IssueMatch:
    issue_id: UUID
    title: str
    status: str
    score: float

    def as_option(self) -> dict:
        return {
            "value": str(self.issue_id),
            "label": self.title,
            "status": self.status,
            "score": round(self.score, 3),
        }


def rank_issues(spoken: str | None, issues: list[Issue]) -> list[IssueMatch]:
    text = normalize(spoken)
    spoken_tokens = {token for token in text.split() if len(token) > 2}
    ranked: list[IssueMatch] = []
    for issue in issues:
        haystack = normalize(f"{issue.title} {issue.description or ''}")
        tokens = {token for token in haystack.split() if len(token) > 2}
        overlap = len(spoken_tokens & tokens) / len(spoken_tokens) if spoken_tokens else 0.0
        ranked.append(IssueMatch(
            issue_id=issue.id,
            title=issue.title,
            status=str(getattr(issue.status, "value", issue.status)),
            score=overlap,
        ))
    return sorted(ranked, key=lambda item: item.score, reverse=True)


def match_issue(
    spoken: str | None, issues: list[Issue]
) -> tuple[UUID | None, list[IssueMatch]]:
    if not issues:
        return None, []
    position = task_position(spoken)
    if position is not None and 1 <= position <= len(issues):
        issue = issues[position - 1]
        return issue.id, []
    ranked = rank_issues(spoken, issues)
    plausible = [item for item in ranked if item.score >= CANDIDATE_THRESHOLD]
    if plausible and plausible[0].score >= ISSUE_MATCH_THRESHOLD and (
        len(plausible) == 1 or plausible[0].score - plausible[1].score >= 0.2
    ):
        return plausible[0].issue_id, []
    return None, (plausible or ranked)[:MAX_CANDIDATES]


@dataclass(frozen=True)
class ResolvedDate:
    value: date | None
    spoken: str
    options: tuple[date, ...] = ()

    @property
    def is_resolved(self) -> bool:
        return self.value is not None


def resolve_date_field(
    value: str | None, *, fallback_text: str | None = None, today: date | None = None
) -> ResolvedDate | None:
    from app.services.voice_dates import resolve_spoken_date

    raw = (value or "").strip()
    if raw:
        try:
            return ResolvedDate(date.fromisoformat(raw), raw)
        except ValueError:
            pass
    spoken = resolve_spoken_date(raw or None, today=today)
    if spoken is None and fallback_text:
        spoken = resolve_spoken_date(fallback_text, today=today)
    if spoken is None:
        return None
    return ResolvedDate(spoken.value, spoken.spoken, spoken.options)
