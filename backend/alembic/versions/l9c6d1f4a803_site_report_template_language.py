"""add immutable site report template language

Revision ID: l9c6d1f4a803
Revises: k8b5c0e3f792
Create Date: 2026-11-13
"""

from alembic import op
import sqlalchemy as sa


revision = "l9c6d1f4a803"
down_revision = "k8b5c0e3f792"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "site_report_templates",
        sa.Column("language", sa.String(length=2), server_default="en", nullable=False),
    )
    op.create_check_constraint(
        "ck_site_report_templates_language",
        "site_report_templates",
        "language IN ('ar', 'en')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_site_report_templates_language",
        "site_report_templates",
        type_="check",
    )
    op.drop_column("site_report_templates", "language")
