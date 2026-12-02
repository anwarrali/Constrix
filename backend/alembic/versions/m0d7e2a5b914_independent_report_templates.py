"""allow project-scoped templates for independent projects

Revision ID: m0d7e2a5b914
Revises: l9c6d1f4a803
Create Date: 2026-11-14
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "m0d7e2a5b914"
down_revision = "l9c6d1f4a803"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("site_report_templates", "company_id", nullable=True)
    op.add_column(
        "site_report_templates",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_site_report_templates_project_id",
        "site_report_templates",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_site_report_templates_project_id",
        "site_report_templates",
        ["project_id"],
    )
    op.create_unique_constraint(
        "uq_project_site_report_template_version",
        "site_report_templates",
        ["project_id", "name", "version"],
    )
    op.create_check_constraint(
        "ck_site_report_template_single_scope",
        "site_report_templates",
        "(company_id IS NOT NULL AND project_id IS NULL) OR "
        "(company_id IS NULL AND project_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_site_report_template_single_scope",
        "site_report_templates",
        type_="check",
    )
    op.drop_constraint(
        "uq_project_site_report_template_version",
        "site_report_templates",
        type_="unique",
    )
    op.drop_index("ix_site_report_templates_project_id", table_name="site_report_templates")
    op.drop_constraint(
        "fk_site_report_templates_project_id",
        "site_report_templates",
        type_="foreignkey",
    )
    op.drop_column("site_report_templates", "project_id")
    op.alter_column("site_report_templates", "company_id", nullable=False)
