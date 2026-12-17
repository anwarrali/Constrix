from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f59d2c8e4a13"
down_revision: Union[str, None] = "e48c1b6d3f27"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_ON_A_PROJECT = (
    "org_admin", "office_director", "technical_director", "project_manager",
    "senior_engineer", "engineer", "site_engineer", "bim_engineer",
    "cad_technician", "surveyor", "document_controller", "office_staff",
    "client_representative", "contractor_representative",
    "subcontractor_representative", "external_reviewer", "legacy_consultant",
)

NEW_CODES = {
    "document.view": _ON_A_PROJECT,
    "site_report.view": _ON_A_PROJECT,
    "issue.view": _ON_A_PROJECT,
    "design_change.view": _ON_A_PROJECT,
    "client_portal.view": ("org_admin", "office_director", "client_representative"),
}


def upgrade() -> None:
    connection = op.get_bind()
    for code, role_codes in NEW_CODES.items():
        connection.execute(
            sa.text("""
                INSERT INTO role_permissions (id, role_id, permission_code, allowed, created_at, updated_at)
                SELECT gen_random_uuid(), r.id, :code, true, now(), now()
                FROM roles r
                WHERE r.code = ANY(:role_codes)
                  AND NOT EXISTS (
                      SELECT 1 FROM role_permissions rp
                      WHERE rp.role_id = r.id AND rp.permission_code = :code
                  )
            """),
            {"code": code, "role_codes": list(role_codes)},
        )


def downgrade() -> None:
    connection = op.get_bind()
    for code in NEW_CODES:
        connection.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
            {"code": code},
        )
