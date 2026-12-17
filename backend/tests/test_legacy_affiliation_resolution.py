from __future__ import annotations

import pytest

from app.core.role_templates import BY_CODE_TEMPLATE, LEGACY_CONSULTANT_TEMPLATE
from app.db.legacy_rbac import (
    LEGACY_ROLE_MAP,
    SUPPORTED_AFFILIATIONS,
    UnknownAffiliation,
    UnknownLegacyRole,
    template_for_legacy,
)

LEGACY_ROLES = ("ADMIN", "OWNER", "PROJECT_MANAGER", "ENGINEER", "CONSULTANT", "WORKER")

RECOGNISED = ("internal_engineer", "main_contractor", "external_consultant")

UNRECOGNISED = (
    "main_contracter",
    "maincontractor",
    "Main_Contractor",
    " main_contractor",
    "main_contractor ",
    "subcontractor",
    "external-consultant",
    "contractor",
    "",
    "none",
    "null",
    "unknown",
)


def _template(code):
    return LEGACY_CONSULTANT_TEMPLATE if code == LEGACY_CONSULTANT_TEMPLATE.code else BY_CODE_TEMPLATE[code]


def test_the_supported_set_is_exactly_the_three_the_retired_model_used():
    assert SUPPORTED_AFFILIATIONS == frozenset(RECOGNISED)


def test_every_mapped_code_is_a_seeded_template():
    for code in LEGACY_ROLE_MAP.values():
        assert _template(code).code == code


def test_main_contractor_is_the_external_contractor_template():
    code = template_for_legacy("ENGINEER", "main_contractor")
    assert code == "contractor_representative"
    assert _template(code).is_internal_only is False


def test_internal_engineer_is_the_internal_engineer_template():
    code = template_for_legacy("ENGINEER", "internal_engineer")
    assert code == "engineer"
    assert _template(code).is_internal_only is True


def test_external_consultant_is_office_review_staff():
    code = template_for_legacy("ENGINEER", "external_consultant")
    assert code == "senior_engineer"
    assert _template(code).is_internal_only is True


@pytest.mark.parametrize(
    "role, expected",
    [
        ("ADMIN", "org_admin"),
        ("PROJECT_MANAGER", "project_manager"),
        ("ENGINEER", "engineer"),
        ("OWNER", "client_representative"),
        ("WORKER", "archived_field_staff"),
        ("CONSULTANT", "legacy_consultant"),
    ],
)
def test_affiliation_none_uses_the_role_only_mapping(role, expected):
    assert template_for_legacy(role, None) == expected


@pytest.mark.parametrize("affiliation", RECOGNISED)
def test_a_role_that_never_carried_an_affiliation_ignores_a_recognised_one(affiliation):
    assert template_for_legacy("OWNER", affiliation) == "client_representative"


@pytest.mark.parametrize("affiliation", UNRECOGNISED)
def test_an_unrecognised_affiliation_is_refused(affiliation):
    with pytest.raises(UnknownAffiliation):
        template_for_legacy("ENGINEER", affiliation)


def test_the_original_typo_no_longer_becomes_an_internal_engineer():
    with pytest.raises(UnknownAffiliation) as excinfo:
        template_for_legacy("ENGINEER", "main_contracter")
    message = str(excinfo.value)
    assert "main_contracter" in message
    assert "main_contractor" in message, "the message should show the valid values"


@pytest.mark.parametrize("role", LEGACY_ROLES)
@pytest.mark.parametrize("affiliation", UNRECOGNISED)
def test_no_unrecognised_affiliation_produces_any_template_for_any_role(role, affiliation):
    with pytest.raises(UnknownAffiliation):
        result = template_for_legacy(role, affiliation)
        pytest.fail(f"resolved to {result!r} instead of refusing")


@pytest.mark.parametrize("role", ["", "SUPERUSER", "contractor", None])
def test_an_unrecognised_role_is_refused(role):
    with pytest.raises(UnknownLegacyRole):
        template_for_legacy(role, None)
