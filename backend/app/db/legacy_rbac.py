from __future__ import annotations

LEGACY_ROLE_MAP: dict[tuple[str, str | None], str] = {
    ("ADMIN", None): "org_admin",
    ("PROJECT_MANAGER", None): "project_manager",
    ("ENGINEER", "internal_engineer"): "engineer",
    ("ENGINEER", "main_contractor"): "contractor_representative",
    ("ENGINEER", "external_consultant"): "senior_engineer",
    ("ENGINEER", None): "engineer",
    ("OWNER", None): "client_representative",
    ("WORKER", None): "archived_field_staff",
    ("CONSULTANT", None): "legacy_consultant",
}

SUPPORTED_AFFILIATIONS: frozenset[str] = frozenset(
    affiliation for _role, affiliation in LEGACY_ROLE_MAP if affiliation is not None
)

LEGACY_INHERITS: dict[str, str | None] = {
    "org_admin": "ADMIN",
    "office_director": "ADMIN",
    "technical_director": "ADMIN",
    "project_manager": "PROJECT_MANAGER",
    "senior_engineer": "ENGINEER",
    "engineer": "ENGINEER",
    "site_engineer": "ENGINEER",
    "bim_engineer": "ENGINEER",
    "cad_technician": "ENGINEER",
    "surveyor": "ENGINEER",
    "document_controller": "ENGINEER",
    "office_staff": None,
    "client_representative": "OWNER",
    "contractor_representative": "ENGINEER",
    "subcontractor_representative": "ENGINEER",
    "external_reviewer": "ENGINEER",
    "archived_field_staff": None,
    "legacy_consultant": "CONSULTANT",
}

CONTRACTOR_AFFILIATIONS = frozenset({"main_contractor"})


class UnknownAffiliation(ValueError):
    pass


class UnknownLegacyRole(ValueError):
    pass


def template_for_legacy(role: str, affiliation: str | None) -> str:
    if affiliation is not None and affiliation not in SUPPORTED_AFFILIATIONS:
        raise UnknownAffiliation(
            f"Unrecognised engineer_affiliation {affiliation!r} for role {role}. "
            f"Supported values are {sorted(SUPPORTED_AFFILIATIONS)}."
        )
    key = (role or "").upper()
    code = LEGACY_ROLE_MAP.get((key, affiliation)) or LEGACY_ROLE_MAP.get((key, None))
    if code is None:
        raise UnknownLegacyRole(f"Unrecognised legacy role {role!r}")
    return code
