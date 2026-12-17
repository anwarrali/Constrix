from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import SessionLocal
from app.models.company import Company
from app.models.document import Document
from app.models.enums import (
    DocumentType, FieldSubmissionStatus, ProjectStatus, TaskStatus, UserStatus,
)
from app.models.field_submission import FieldSubmission
from app.models.permission import UserPermissionOverride
from app.models.project import Project, ProjectMember
from app.models.rbac import (
    Discipline, DocumentPartyShare, ProjectMemberDiscipline, ProjectParty,
    RolePermission, UserDiscipline,
)
from app.models.site_report import SiteReport
from app.models.task import Task
from app.models.user import User
from app.services import rbac, work_scope
from app.services.authorization import effective_permissions, has_permission
from app.services.document_access import readable_document_ids
from app.services.field_submission_authorization import (
    can_review_field_submission, can_submit_field_evidence,
)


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
def world(db):
    suffix = uuid4().hex[:10]
    rbac.seed_disciplines(db)
    roles = rbac.seed_roles(db)
    office = Company(name=f"Security Office {suffix}", kind="CONSULTING_OFFICE", is_active=True)
    db.add(office)
    db.flush()

    disciplines = {
        row.code: row for row in db.query(Discipline).filter(
            Discipline.organization_id.is_(None)
        ).all()
    }

    def user(name, role_code, status=UserStatus.ACTIVE):
        role = roles[role_code]
        person = User(
            full_name=name, email=f"{name.lower()}-{suffix}@test.local",
            hashed_password="x", status=status,
            company_id=office.id, org_role_id=role.id,
            is_internal=role.is_internal_only,
        )
        db.add(person)
        db.flush()
        return person

    manager = user("SecManager", "project_manager")
    office_engineer = user("SecEngineer", "engineer")
    site_civil = user("SecSiteCivil", "site_engineer")
    site_elec = user("SecSiteElec", "site_engineer")
    reviewer = user("SecReviewer", "senior_engineer")
    contractor_person = user("SecContractor", "contractor_representative")
    sub_person = user("SecSub", "subcontractor_representative")
    client_person = user("SecClient", "client_representative")
    retired_worker = user(
        "SecRetiredWorker", "archived_field_staff", UserStatus.INACTIVE,
    )

    project = Project(
        name=f"Security Project {suffix}", status=ProjectStatus.ACTIVE,
        company_id=office.id, project_manager_id=manager.id, owner_id=client_person.id,
    )
    db.add(project)
    db.flush()

    main_contractor = ProjectParty(
        project_id=project.id, kind="MAIN_CONTRACTOR",
        display_name=f"Main {suffix}", is_primary=True,
    )
    db.add(main_contractor)
    db.flush()
    subcontractor = ProjectParty(
        project_id=project.id, kind="SUBCONTRACTOR", display_name=f"Sub {suffix}",
        parent_party_id=main_contractor.id,
    )
    client_party = ProjectParty(
        project_id=project.id, kind="CLIENT", display_name=f"Client {suffix}",
    )
    db.add_all([subcontractor, client_party])
    db.flush()

    def member(person, role_code, *, party=None, site=False, discipline=None):
        row = ProjectMember(
            project_id=project.id, user_id=person.id,
            project_role_id=roles[role_code].id, is_active=True,
            is_site_engineer=site, party_id=party.id if party else None,
        )
        db.add(row)
        db.flush()
        if discipline:
            db.add(UserDiscipline(user_id=person.id, discipline_id=disciplines[discipline].id))
            db.add(ProjectMemberDiscipline(
                project_member_id=row.id, discipline_id=disciplines[discipline].id,
            ))
            db.flush()
        return row

    member(manager, "project_manager")
    member(office_engineer, "engineer")
    civil_member = member(site_civil, "site_engineer", site=True, discipline="civil")
    elec_member = member(site_elec, "site_engineer", site=True, discipline="electrical")
    member(reviewer, "senior_engineer", discipline="mechanical")
    member(contractor_person, "contractor_representative", party=main_contractor)
    member(sub_person, "subcontractor_representative", party=subcontractor)
    member(client_person, "client_representative", party=client_party)

    civil_task = Task(
        project_id=project.id, name="Slab", task_code=f"C-{suffix[:5]}",
        status=TaskStatus.IN_PROGRESS, created_by_id=manager.id, discipline="civil",
    )
    done_task = Task(
        project_id=project.id, name="Approved", task_code=f"D-{suffix[:5]}",
        status=TaskStatus.DONE, review_status="approved", created_by_id=manager.id,
    )
    db.add_all([civil_task, done_task])
    db.flush()
    civil_task.assignees.append(site_civil)
    db.flush()

    drawing = Document(
        project_id=project.id, uploaded_by_id=office_engineer.id,
        title=f"Drawing {suffix}", document_type=DocumentType.DRAWING, file_url="/x/d.pdf",
    )
    contract = Document(
        project_id=project.id, uploaded_by_id=manager.id,
        title=f"Contract {suffix}", document_type=DocumentType.CONTRACT, file_url="/x/c.pdf",
    )
    db.add_all([drawing, contract])
    db.flush()

    return {
        "suffix": suffix, "office": office, "project": project, "roles": roles,
        "disciplines": disciplines, "manager": manager,
        "office_engineer": office_engineer, "site_civil": site_civil,
        "site_elec": site_elec, "reviewer": reviewer,
        "contractor_person": contractor_person, "sub_person": sub_person,
        "client_person": client_person, "retired_worker": retired_worker,
        "main_contractor": main_contractor, "subcontractor": subcontractor,
        "client_party": client_party, "civil_task": civil_task,
        "done_task": done_task, "drawing": drawing, "contract": contract,
        "civil_member": civil_member, "elec_member": elec_member,
    }


def test_1_an_internal_office_engineer_reaches_their_permitted_work(db, world):
    person = world["office_engineer"]
    project_id = world["project"].id
    assert has_permission(db, person, "task.view", project_id)
    assert has_permission(db, person, "document.upload", project_id)
    assert has_permission(db, person, "issue.create", project_id)
    assert len(readable_document_ids(db, person, project_id)) == 2


def test_2_a_site_engineer_can_file_site_and_field_evidence(db, world):
    person = world["site_civil"]
    project_id = world["project"].id
    assert has_permission(db, person, "site_report.submit", project_id)
    assert has_permission(db, person, "field_evidence.submit", project_id)
    assert work_scope.is_site_engineer(db, person, project_id)
    assert can_submit_field_evidence(db, person, world["civil_task"])

    submission = FieldSubmission(
        project_id=project_id, task_id=world["civil_task"].id,
        submitted_by_id=person.id, description="Formwork complete",
        status=FieldSubmissionStatus.SUBMITTED,
    )
    db.add(submission)
    db.flush()
    assert submission.submitted_by_id == person.id
    assert not can_review_field_submission(db, person, submission)
    assert can_review_field_submission(db, world["manager"], submission)


def test_3_several_site_engineers_coexist_with_different_disciplines(db, world):
    project_id = world["project"].id
    ids = work_scope.site_engineer_ids(db, project_id)
    assert ids == {world["site_civil"].id, world["site_elec"].id}
    assert work_scope.site_engineer_ids(db, project_id, discipline_codes={"civil"}) == {
        world["site_civil"].id
    }
    civil_report = SiteReport(
        project_id=project_id, task_id=world["civil_task"].id,
        submitted_by_id=world["site_civil"].id, report_date=date(2026, 4, 1),
        review_status="submitted",
        discipline_id=work_scope.report_discipline_id(
            db, world["site_civil"], project_id, world["civil_task"],
        ),
    )
    elec_report = SiteReport(
        project_id=project_id, submitted_by_id=world["site_elec"].id,
        report_date=date(2026, 4, 1), review_status="submitted",
        discipline_id=work_scope.report_discipline_id(
            db, world["site_elec"], project_id, None,
        ),
    )
    db.add_all([civil_report, elec_report])
    db.flush()
    assert civil_report.discipline_id == world["disciplines"]["civil"].id
    assert elec_report.discipline_id == world["disciplines"]["electrical"].id


def test_4_discipline_scope_narrows_only_who_it_should(db, world):
    project_id = world["project"].id
    assert work_scope.scoped_discipline_codes(db, world["reviewer"], project_id) == {
        "mechanical"
    }
    assert work_scope.scoped_discipline_codes(db, world["manager"], project_id) is None
    assert work_scope.scoped_discipline_codes(
        db, world["office_engineer"], project_id
    ) is None
    assert effective_permissions(db, world["site_civil"], project_id) == \
        effective_permissions(db, world["site_elec"], project_id)


def test_5_a_contractor_sees_only_what_was_explicitly_shared(db, world):
    person = world["contractor_person"]
    project_id = world["project"].id
    assert readable_document_ids(db, person, project_id) == []

    db.add(DocumentPartyShare(
        document_id=world["drawing"].id, party_id=world["main_contractor"].id,
    ))
    db.flush()
    assert readable_document_ids(db, person, project_id) == [world["drawing"].id]


def test_6_a_subcontractor_does_not_inherit_its_contractor_s_access(db, world):
    db.add(DocumentPartyShare(
        document_id=world["drawing"].id, party_id=world["main_contractor"].id,
    ))
    db.flush()
    project_id = world["project"].id
    assert readable_document_ids(db, world["contractor_person"], project_id) == [
        world["drawing"].id
    ]
    assert readable_document_ids(db, world["sub_person"], project_id) == []
    assert world["subcontractor"].parent_party_id == world["main_contractor"].id


NEVER_EXTERNAL_AUTHORITY = (
    "task.review", "design_change.approve", "cost_validation.review",
    "field_evidence.verify", "site_report.verify",
    "ai.review_insight", "ai.promote_insight",
    "project.manage_members", "project.manage_parties",
    "document.share_external", "project.edit", "project.invite_external",
    "project.delete",
)

DELEGABLE_OFFICE_WORK = ("task.create", "task.edit", "schedule.edit", "issue.resolve", "message.broadcast",
                         "agents.view")
PLATFORM_AUTHORITY = (
    "platform.manage_users", "platform.manage_permissions",
    "platform.view_all_projects", "platform.work_in_all_projects", "platform.create_project",
    "org.manage_roles", "org.manage_disciplines", "org.manage_settings",
)


def test_7_an_override_cannot_give_an_external_participant_office_authority(db, world):
    project_id = world["project"].id
    for person in (world["contractor_person"], world["sub_person"], world["client_person"]):
        for code in NEVER_EXTERNAL_AUTHORITY + PLATFORM_AUTHORITY:
            db.add(UserPermissionOverride(
                user_id=person.id, permission_code=code, allowed=True,
                project_id=project_id, reason="deliberate mistake, for the test",
            ))
        db.flush()
        granted = effective_permissions(db, person, project_id)
        leaked = granted & set(NEVER_EXTERNAL_AUTHORITY + PLATFORM_AUTHORITY)
        assert leaked == set(), f"{person.full_name} leaked {sorted(leaked)}"


def test_7c_an_external_role_never_inherits_office_work_either(db, world):
    granted = effective_permissions(db, world["contractor_person"], world["project"].id)
    assert not (granted & set(DELEGABLE_OFFICE_WORK)), (
        "office work must not be inherited from a role"
    )


def test_7d_office_work_can_be_delegated_to_a_contractor_deliberately(db, world):
    project_id = world["project"].id
    person = world["contractor_person"]
    for code in DELEGABLE_OFFICE_WORK:
        db.add(UserPermissionOverride(
            user_id=person.id, permission_code=code, allowed=True,
            project_id=project_id, reason="the office delegated this deliberately",
        ))
    db.flush()

    granted = effective_permissions(db, person, project_id)
    assert set(DELEGABLE_OFFICE_WORK) <= granted, (
        "a deliberate, project-scoped grant must take effect"
    )
    assert not (granted & set(NEVER_EXTERNAL_AUTHORITY)), (
        "delegating office work must never carry certification with it"
    )
    assert not (effective_permissions(db, person, None) & set(DELEGABLE_OFFICE_WORK))


def test_7e_the_two_ceilings_agree_with_the_catalogue(db, world):
    from app.services import rbac as rbac_service

    assert set(NEVER_EXTERNAL_AUTHORITY) == set(rbac_service.NEVER_EXTERNAL)
    assert set(DELEGABLE_OFFICE_WORK) == set(rbac_service.OFFICE_ONLY) - set(rbac_service.NEVER_EXTERNAL)
    assert set(rbac_service.NEVER_EXTERNAL) <= set(rbac_service.OFFICE_ONLY)


def test_7b_a_role_edit_cannot_give_an_external_participant_office_authority(db, world):
    role = world["roles"]["contractor_representative"]
    for code in ("design_change.approve", "task.review", "platform.manage_users"):
        rbac.set_role_permission(db, role=role, code=code, allowed=True)
    db.flush()
    assert {"design_change.approve", "task.review", "platform.manage_users"} <=         rbac.role_permission_codes(db, role.id), "the role really does hold them"
    granted = effective_permissions(db, world["contractor_person"], world["project"].id)
    assert "design_change.approve" not in granted
    assert "task.review" not in granted
    assert "platform.manage_users" not in granted


def test_8_client_isolation_holds(db, world):
    person = world["client_person"]
    project_id = world["project"].id
    readable = set(readable_document_ids(db, person, project_id))
    assert world["contract"].id in readable, "official project files"
    assert world["drawing"].id not in readable, "work in progress"
    granted = effective_permissions(db, person, project_id)
    assert granted & set(NEVER_EXTERNAL_AUTHORITY) == set()
    assert granted & set(DELEGABLE_OFFICE_WORK) == set()
    assert granted & set(PLATFORM_AUTHORITY) == set()


def test_8b_a_client_cannot_reach_another_project(db, world):
    from app.core.deps import accessible_project_ids

    other = Project(
        name=f"Other {world['suffix']}", status=ProjectStatus.ACTIVE,
        company_id=world["office"].id, project_manager_id=world["manager"].id,
    )
    db.add(other)
    db.flush()
    reachable = accessible_project_ids(db, world["client_person"])
    assert reachable is not None
    assert other.id not in reachable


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


def test_9_agent_findings_never_reach_an_external_participant(db, world):
    from app.services.agents import finding_routing

    externals = {
        world["contractor_person"].id, world["sub_person"].id, world["client_person"].id,
    }
    for affected in ({}, {"disciplines": ["civil"]}, {"disciplines": ["STRUCTURAL"]},
                     {"disciplines": ["PLUMBING"]}):
        recipients = finding_routing.resolve(
            db, project_id=world["project"].id, insight=_Insight(affected, world["project"].id),
            principal=world["manager"],
        )
        assert recipients.user_ids & externals == set(), affected


def test_9b_every_recipient_could_actually_open_the_finding(db, world):
    from app.services.agents import finding_routing

    recipients = finding_routing.resolve(
        db, project_id=world["project"].id,
        insight=_Insight({"disciplines": ["civil"]}, world["project"].id), principal=world["manager"],
    )
    for user_id in recipients.user_ids:
        person = db.get(User, user_id)
        assert has_permission(db, person, "ai.review_insight", world["project"].id)


def test_10_a_retired_worker_account_cannot_regain_permissions(db, world):
    person = world["retired_worker"]
    assert effective_permissions(db, person) == set()

    person.status = UserStatus.ACTIVE
    db.flush()
    assert effective_permissions(db, person) == set()

    db.add(UserPermissionOverride(
        user_id=person.id, permission_code="task.view", allowed=True,
    ))
    db.flush()
    granted = effective_permissions(db, person)
    assert granted == {"task.view"}, "only what was explicitly granted, nothing inherited"


def test_10b_worker_is_not_an_assignable_role_template(db, world):
    from app.core.role_templates import TEMPLATES

    codes = {template.code for template in TEMPLATES}
    assert "worker" not in codes
    archived = next(item for item in TEMPLATES if item.code == "archived_field_staff")
    assert archived.permissions() == set()


def test_11_a_permission_change_takes_effect_through_the_central_layer(db, world):
    person = world["office_engineer"]
    project_id = world["project"].id
    assert has_permission(db, person, "document.upload", project_id)

    role_id = person.org_role_id
    row = db.query(RolePermission).filter(
        RolePermission.role_id == role_id,
        RolePermission.permission_code == "document.upload",
    ).first()
    db.delete(row)
    db.flush()

    assert not has_permission(db, person, "document.upload", project_id)
    assert "document.upload" not in effective_permissions(db, person, project_id)


def test_11b_voice_and_the_tool_layer_read_the_same_answer(db, world):
    from app.services.voice_capabilities import CAPABILITIES, is_available

    person = world["site_civil"]
    project_id = world["project"].id
    capability = next(
        item for item in CAPABILITIES
        if item.permission_code == "field_evidence.submit"
    )
    assert is_available(db, user=person, project_id=project_id, capability=capability)

    role_row = db.query(RolePermission).filter(
        RolePermission.role_id == person.org_role_id,
        RolePermission.permission_code == "field_evidence.submit",
    ).first()
    db.delete(role_row)
    db.flush()
    assert not is_available(
        db, user=person, project_id=project_id, capability=capability
    )


def test_12_no_new_account_can_be_provisioned_as_a_worker(db, world):
    from fastapi import HTTPException

    from app.api.users import _requested_org_role
    from app.services.user_service import create_provisioned_user

    archived = world["roles"]["archived_field_staff"]
    with pytest.raises(HTTPException) as refusal:
        _requested_org_role(db, archived.id)
    assert refusal.value.status_code == 400
    assert _requested_org_role(db, world["roles"]["engineer"].id).code == "engineer"

    admin = User(
        full_name="SecProvisioner", email=f"secprov-{world['suffix']}@test.local",
        hashed_password="x", status=UserStatus.ACTIVE, company_id=world["office"].id,
        org_role_id=world["roles"]["org_admin"].id, is_internal=True,
    )
    db.add(admin)
    db.flush()
    with pytest.raises(ValueError, match="cannot be used to create accounts"):
        create_provisioned_user(
            db, creator=admin, email=f"newworker-{world['suffix']}@test.local",
            full_name="New Worker", org_role=archived,
            password="Sufficiently-Long-1", send_email=False,
        )


def test_12b_site_responsibility_follows_the_assignment_not_the_legacy_role(db, world):
    project_id = world["project"].id

    manager_member = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == world["manager"].id,
    ).one()
    manager_member.is_site_engineer = True
    db.flush()
    assert work_scope.is_site_engineer(db, world["manager"], project_id) is True
    assert world["manager"].id in work_scope.site_engineer_ids(db, project_id)

    contractor_member = db.query(ProjectMember).filter(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == world["contractor_person"].id,
    ).one()
    assert contractor_member.party_id is not None
    assert contractor_member.is_site_engineer is False
    assert rbac.membership_context(
        db, world["contractor_person"].id, project_id,
    ).is_external is True


def test_12c_field_evidence_serialises_with_the_renamed_author(db, world):
    from app.schemas.field_submission import (
        EvidencePhotoArchiveItem, FieldSubmissionOut,
    )

    submitter = User(
        full_name="SecEvidenceAuthor",
        email=f"evidence-{world['suffix']}@example.com",
        hashed_password="x", status=UserStatus.ACTIVE,
        company_id=world["office"].id,
        org_role_id=world["roles"]["site_engineer"].id, is_internal=True,
    )
    db.add(submitter)
    db.flush()
    submission = FieldSubmission(
        project_id=world["project"].id, task_id=world["civil_task"].id,
        submitted_by_id=submitter.id,
        description="Slab poured", status=FieldSubmissionStatus.SUBMITTED,
    )
    db.add(submission)
    db.flush()
    db.refresh(submission)

    rendered = FieldSubmissionOut.model_validate(submission)
    assert rendered.submitted_by_id == submitter.id
    assert rendered.submitted_by.id == submitter.id
    assert "workerId" not in rendered.model_dump(by_alias=True)
    assert "submittedById" in rendered.model_dump(by_alias=True)

    fields = set(EvidencePhotoArchiveItem.model_fields)
    assert {"submitted_by_id", "submitted_by_name"} <= fields
    assert not {"worker_id", "worker_name"} & fields
