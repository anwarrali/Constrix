from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e48c1b6d3f27"
down_revision: Union[str, None] = "d26b9f4a1e08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TEMPLATE_LEGACY_ROLE = {
    "org_admin": "ADMIN",
    "office_director": "ADMIN",
    "technical_director": "PROJECT_MANAGER",
    "project_manager": "PROJECT_MANAGER",
    "senior_engineer": "ENGINEER",
    "engineer": "ENGINEER",
    "site_engineer": "ENGINEER",
    "bim_engineer": "ENGINEER",
    "cad_technician": "ENGINEER",
    "surveyor": "ENGINEER",
    "document_controller": "ENGINEER",
    "office_staff": "ENGINEER",
    "client_representative": "OWNER",
    "contractor_representative": "ENGINEER",
    "subcontractor_representative": "ENGINEER",
    "external_reviewer": "ENGINEER",
    "legacy_consultant": "CONSULTANT",
}

TEMPLATE_AFFILIATION = {
    "contractor_representative": "main_contractor",
    "subcontractor_representative": "main_contractor",
}


def upgrade() -> None:
    op.add_column("roles", sa.Column("legacy_role", sa.String(length=30), nullable=True))
    op.add_column("roles", sa.Column("legacy_affiliation", sa.String(length=40), nullable=True))

    connection = op.get_bind()
    for code, legacy_role in TEMPLATE_LEGACY_ROLE.items():
        connection.execute(
            sa.text("UPDATE roles SET legacy_role = :legacy WHERE code = :code"),
            {"legacy": legacy_role, "code": code},
        )
    for code, affiliation in TEMPLATE_AFFILIATION.items():
        connection.execute(
            sa.text("UPDATE roles SET legacy_affiliation = :aff WHERE code = :code"),
            {"aff": affiliation, "code": code},
        )
    connection.execute(
        sa.text("""
            UPDATE roles
            SET legacy_role = 'ENGINEER'
            WHERE legacy_role IS NULL AND code <> 'archived_field_staff'
        """)
    )


def downgrade() -> None:
    op.drop_column("roles", "legacy_affiliation")
    op.drop_column("roles", "legacy_role")
