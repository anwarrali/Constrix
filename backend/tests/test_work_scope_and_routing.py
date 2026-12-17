from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import SessionLocal
from app.models.company import Company
from app.models.enums import (
    ConsultantApprovalMode, ProjectStatus, TaskStatus, UserStatus,
)
from app.models.permission import UserPermissionOverride
from app.models.project import Project, ProjectConsultantReviewer, ProjectMember
from app.models.rbac import (
    Discipline, ProjectMemberDiscipline, ProjectParty, UserDiscipline,
)
from app.models.site_report import SiteReport
from app.models.task import Task
from app.models.user import User
from app.services import rbac, work_scope
from app.services.authorization import effective_permissions, has_permission
from tests.office_roles import with_office_role


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:  # pragma: no cover - only without a database
        session.close()
        pytest.skip("database is not reachable")
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def office(db):
    suffix = uuid4().hex[:10]
    rbac.seed_disciplines(db)
    roles = rbac.seed_roles(db)
    company = Company(name=f"Scope Office {suffix}", kind="CONSULTING_OFFICE", is_active=True)
    db.add(company)
    db.flush()

    def user(name, role_code):
        role = roles[role_code]
        person = User(
            full_name=name, email=f"{name.lower()}-{suffix}@test.local",
            hashed_password="x", status=UserStatus.ACTIVE,
            company_id=company.id, org_role_id=role.id,
            is_internal=role.is_internal_only,
        )
        db.add(person)
        db.flush()
        return person

    manager = user("Manager", "project_manager")
    reviewer = user("Reviewer", "senior_engineer")
    site_civil = user("SiteCivil", "site_engineer")
    site_elec = user("SiteElec", "site_engineer")
    doer = user("Doer", "engineer")
    contractor_person = user("ContractorRep", "contractor_representative")

    project = Project(
        name=f"Scope Project {suffix}", status=ProjectStatus.ACTIVE,
        company_id=company.id, project_manager_id=manager.id,
        consultant_approval_mode=ConsultantApprovalMode.DISCIPLINE_BASED_REVIEW,
    )
    db.add(project)
    db.flush()

    contractor_party = ProjectParty(
        project_id=project.id, kind="MAIN_CONTRACTOR",
        display_name=f"Contractor {suffix}", is_primary=True,
    )
    db.add(contractor_party)
    db.flush()

    def member(person, role_code, *, party=None, site=False):
        row = ProjectMember(
            project_id=project.id, user_id=person.id,
            project_role_id=roles[role_code].id, is_active=True,
            is_site_engineer=site, party_id=party.id if party else None,
        )
        db.add(row)
        db.flush()
        return row

    manager_member = member(manager, "project_manager")
    reviewer_member = member(reviewer, "senior_engineer")
    civil_member = member(site_civil, "site_engineer", site=True)
    elec_member = member(site_elec, "site_engineer", site=True)
    doer_member = member(doer, "engineer")
    member(contractor_person, "contractor_representative", party=contractor_party)

    disciplines = {
        row.code: row for row in db.query(Discipline).filter(
            Discipline.organization_id.is_(None)
        ).all()
    }

    def assign_discipline(person, membership, code):
        db.add(UserDiscipline(user_id=person.id, discipline_id=disciplines[code].id,
                              is_primary=True))
        db.add(ProjectMemberDiscipline(project_member_id=membership.id,
                                       discipline_id=disciplines[code].id))

    assign_discipline(site_civil, civil_member, "civil")
    assign_discipline(site_elec, elec_member, "electrical")
    assign_discipline(reviewer, reviewer_member, "mechanical")
    db.flush()

    civil_task = Task(
        project_id=project.id, name="Slab pour", task_code=f"C-{suffix[:5]}",
        status=TaskStatus.IN_PROGRESS, created_by_id=manager.id, discipline="civil",
        review_required=True,
    )
    elec_task = Task(
        project_id=project.id, name="Cable tray", task_code=f"E-{suffix[:5]}",
        status=TaskStatus.IN_PROGRESS, created_by_id=manager.id, discipline="electrical",
        review_required=True,
    )
    mech_task = Task(
        project_id=project.id, name="Ductwork", task_code=f"M-{suffix[:5]}",
        status=TaskStatus.IN_PROGRESS, created_by_id=manager.id, discipline="mechanical",
        review_required=True,
    )
    db.add_all([civil_task, elec_task, mech_task])
    db.flush()
    civil_task.assignees.append(doer)
    db.flush()

    db.add(ProjectConsultantReviewer(
        project_id=project.id, user_id=reviewer.id, discipline="mechanical",
    ))
    db.flush()

    return {
        "suffix": suffix, "company": company, "project": project, "roles": roles,
        "disciplines": disciplines, "manager": manager, "reviewer": reviewer,
        "site_civil": site_civil, "site_elec": site_elec, "doer": doer,
        "contractor_person": contractor_person, "contractor_party": contractor_party,
        "civil_task": civil_task, "elec_task": elec_task, "mech_task": mech_task,
        "civil_member": civil_member, "elec_member": elec_member,
    }


OFFICE_AUTHORITY = (
    "task.review", "design_change.approve", "cost_validation.review",
    "field_evidence.verify", "site_report.verify", "issue.resolve",
    "project.manage_members", "task.create", "task.edit", "schedule.edit",
)


def test_an_external_participant_holds_none_of_the_office_authority(db, office):
    granted = effective_permissions(db, office["contractor_person"], office["project"].id)
    for code in OFFICE_AUTHORITY:
        assert code not in granted, code


def test_an_override_cannot_give_an_external_participant_certification(db, office):
    person = office["contractor_person"]
    for code in ("design_change.approve", "task.review"):
        db.add(UserPermissionOverride(
            user_id=person.id, permission_code=code, allowed=True,
            project_id=office["project"].id, reason="deliberate mistake, for the test",
        ))
    db.flush()
    for code in ("design_change.approve", "task.review"):
        assert not has_permission(db, person, code, office["project"].id), code


def test_office_work_reaches_an_external_participant_only_by_decision(db, office):
    person = office["contractor_person"]
    project_id = office["project"].id

    assert not has_permission(db, person, "issue.resolve", project_id), (
        "not inherited from a role"
    )

    db.add(UserPermissionOverride(
        user_id=person.id, permission_code="issue.resolve", allowed=True,
        project_id=project_id, reason="the office delegated this deliberately",
    ))
    db.flush()
    assert has_permission(db, person, "issue.resolve", project_id), (
        "a deliberate grant takes effect"
    )
    assert not has_permission(db, person, "task.review", project_id)


def test_office_staff_keep_that_authority(db, office):
    granted = effective_permissions(db, office["manager"], office["project"].id)
    assert "task.review" in granted
    assert "issue.resolve" in granted
    assert "project.manage_members" in granted


def test_an_external_office_role_makes_the_account_external(db, office):
    contractor = with_office_role(db, User(
        full_name="Contractor", email=f"contractor-{office['suffix']}@test.local",
        hashed_password="x", status=UserStatus.ACTIVE,
    ), "contractor_representative")
    db.add(contractor)
    db.flush()
    assert rbac.is_external_participant(db, contractor, None) is True
    assert "design_change.approve" not in effective_permissions(db, contractor)


def test_an_internal_office_role_is_not_external(db, office):
    person = with_office_role(db, User(
        full_name="Staff", email=f"staff-{office['suffix']}@test.local",
        hashed_password="x", status=UserStatus.ACTIVE,
    ), "engineer")
    db.add(person)
    db.flush()
    assert rbac.is_external_participant(db, person, None) is False


def test_somebody_who_both_holds_and_reviews_work_sees_both(db, office):
    reviewer = office["reviewer"]
    office["civil_task"].assignees.append(reviewer)
    db.flush()

    visible = work_scope.narrow_to_own_work(
        db.query(Task).filter(Task.project_id == office["project"].id),
        db, reviewer, office["project"].id,
    ).all()
    ids = {task.id for task in visible}
    assert office["civil_task"].id in ids, "their own assignment"
    assert office["mech_task"].id in ids, "the work they review"
    assert office["elec_task"].id not in ids, "neither theirs nor reviewed by them"


def test_somebody_doing_work_sees_only_their_own(db, office):
    visible = work_scope.narrow_to_own_work(
        db.query(Task).filter(Task.project_id == office["project"].id),
        db, office["doer"], office["project"].id,
    ).all()
    assert {task.id for task in visible} == {office["civil_task"].id}


def test_whoever_runs_the_project_sees_the_whole_list(db, office):
    assert work_scope.sees_all_tasks(db, office["manager"], office["project"].id)
    visible = work_scope.narrow_to_own_work(
        db.query(Task).filter(Task.project_id == office["project"].id),
        db, office["manager"], office["project"].id,
    ).all()
    assert len(visible) == 3


def test_an_external_participant_is_narrowed_to_their_own_work(db, office):
    assert not work_scope.sees_all_tasks(
        db, office["contractor_person"], office["project"].id
    )
    visible = work_scope.narrow_to_own_work(
        db.query(Task).filter(Task.project_id == office["project"].id),
        db, office["contractor_person"], office["project"].id,
    ).all()
    assert visible == []


def test_a_reviewer_is_narrowed_to_the_disciplines_they_cover(db, office):
    codes = work_scope.scoped_discipline_codes(
        db, office["reviewer"], office["project"].id
    )
    assert codes == {"mechanical"}


def test_office_staff_with_the_permission_are_not_narrowed(db, office):
    assert work_scope.scoped_discipline_codes(
        db, office["manager"], office["project"].id
    ) is None


def test_covering_two_disciplines_widens_the_scope(db, office):
    reviewer = office["reviewer"]
    rbac.set_user_disciplines(
        db, user=reviewer,
        discipline_ids=[office["disciplines"]["mechanical"].id,
                        office["disciplines"]["electrical"].id],
        primary_id=office["disciplines"]["mechanical"].id,
    )
    for row in db.query(ProjectMemberDiscipline).filter(
        ProjectMemberDiscipline.project_member_id.in_(
            db.query(ProjectMember.id).filter(
                ProjectMember.project_id == office["project"].id,
                ProjectMember.user_id == reviewer.id,
            )
        )
    ).all():
        db.delete(row)
    db.flush()
    codes = work_scope.scoped_discipline_codes(db, reviewer, office["project"].id)
    assert codes == {"mechanical", "electrical"}


def test_somebody_with_no_discipline_recorded_is_not_narrowed(db, office):
    assert work_scope.scoped_discipline_codes(
        db, office["doer"], office["project"].id
    ) is None


def test_a_project_can_have_several_site_engineers_of_different_disciplines(db, office):
    ids = work_scope.site_engineer_ids(db, office["project"].id)
    assert ids == {office["site_civil"].id, office["site_elec"].id}

    civil_only = work_scope.site_engineer_ids(
        db, office["project"].id, discipline_codes={"civil"},
    )
    assert civil_only == {office["site_civil"].id}


def test_site_engineer_is_a_project_responsibility_not_a_role(db, office):
    assert work_scope.is_site_engineer(db, office["site_civil"], office["project"].id)
    assert not work_scope.is_site_engineer(db, office["doer"], office["project"].id)


def test_a_report_about_a_task_takes_that_task_s_discipline(db, office):
    resolved = work_scope.report_discipline_id(
        db, office["site_civil"], office["project"].id, office["elec_task"],
    )
    assert resolved == office["disciplines"]["electrical"].id


def test_a_report_with_no_task_takes_the_reporter_s_single_discipline(db, office):
    resolved = work_scope.report_discipline_id(
        db, office["site_civil"], office["project"].id, None,
    )
    assert resolved == office["disciplines"]["civil"].id


def test_a_report_from_somebody_covering_several_disciplines_is_left_open(db, office):
    rbac.set_user_disciplines(
        db, user=office["site_civil"],
        discipline_ids=[office["disciplines"]["civil"].id,
                        office["disciplines"]["architectural"].id],
    )
    for row in db.query(ProjectMemberDiscipline).filter(
        ProjectMemberDiscipline.project_member_id == office["civil_member"].id
    ).all():
        db.delete(row)
    db.flush()
    assert work_scope.report_discipline_id(
        db, office["site_civil"], office["project"].id, None,
    ) is None


def test_reports_from_several_site_engineers_are_distinguishable(db, office):
    reports = []
    for person, task in (
        (office["site_civil"], office["civil_task"]),
        (office["site_elec"], office["elec_task"]),
    ):
        report = SiteReport(
            project_id=office["project"].id, task_id=task.id,
            submitted_by_id=person.id, report_date=date(2026, 3, 2),
            summary_text="Visit record", review_status="submitted",
            discipline_id=work_scope.report_discipline_id(
                db, person, office["project"].id, task,
            ),
        )
        db.add(report)
        reports.append(report)
    db.flush()
    assert reports[0].discipline_id == office["disciplines"]["civil"].id
    assert reports[1].discipline_id == office["disciplines"]["electrical"].id
    assert reports[0].discipline_id != reports[1].discipline_id


class _Insight:
    def __init__(self, affected, project_id):
        self.id = uuid4()
        self.project_id = project_id
        self.affected_json = affected
        self.evidence_json = {"certainty": "UNCERTAIN"}
        self.related_task_ids_json = []
        self.related_issue_ids_json = []
        self.related_evidence_ids_json = []
        self.model_revision_id = None


def test_a_finding_reaches_the_people_whose_discipline_it_is_about(db, office):
    from app.services.agents import finding_routing

    recipients = finding_routing.resolve(
        db, project_id=office["project"].id,
        insight=_Insight({"disciplines": ["electrical"]}, office["project"].id),
        principal=office["manager"],
    )
    assert office["site_elec"].id in recipients.user_ids
    assert office["site_civil"].id not in recipients.user_ids
    assert office["manager"].id in recipients.user_ids, "the accountable person, always"


def test_an_ifc_tagged_finding_is_matched_through_the_discipline_mapping(db, office):
    from app.services.agents import finding_routing

    recipients = finding_routing.resolve(
        db, project_id=office["project"].id,
        insight=_Insight({"disciplines": ["PLUMBING"]}, office["project"].id),
        principal=office["manager"],
    )
    assert office["reviewer"].id in recipients.user_ids
    assert recipients.reasons[office["reviewer"].id].startswith("covers")


def test_a_finding_about_no_particular_discipline_reaches_site_and_project(db, office):
    from app.services.agents import finding_routing

    recipients = finding_routing.resolve(
        db, project_id=office["project"].id, insight=_Insight({}, office["project"].id),
        principal=office["manager"],
    )
    assert {office["site_civil"].id, office["site_elec"].id} <= recipients.user_ids
    assert office["doer"].id not in recipients.user_ids


def test_an_external_participant_is_never_told_about_a_finding(db, office):
    from app.services.agents import finding_routing

    for affected in ({}, {"disciplines": ["civil"]}, {"disciplines": ["PLUMBING"]}):
        recipients = finding_routing.resolve(
            db, project_id=office["project"].id, insight=_Insight(affected, office["project"].id),
            principal=office["manager"],
        )
        assert office["contractor_person"].id not in recipients.user_ids, affected


def test_routing_never_reaches_somebody_who_could_not_open_the_finding(db, office):
    from app.services.agents import finding_routing

    for user_id in finding_routing.resolve(
        db, project_id=office["project"].id,
        insight=_Insight({"disciplines": ["civil"]}, office["project"].id), principal=office["manager"],
    ).user_ids:
        person = db.get(User, user_id)
        assert has_permission(db, person, "ai.review_insight", office["project"].id)


def test_the_accountable_principal_is_included_even_when_nobody_matches(db, office):
    from app.services.agents import finding_routing

    recipients = finding_routing.resolve(
        db, project_id=office["project"].id,
        insight=_Insight({"disciplines": ["quantity_surveying"]}, office["project"].id),
        principal=office["manager"],
    )
    assert recipients.user_ids == {office["manager"].id}
    assert recipients.reasons[office["manager"].id] == "accountable for this project"
