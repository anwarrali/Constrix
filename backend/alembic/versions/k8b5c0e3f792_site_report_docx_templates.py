"""Company Word templates for deterministic site-report exports.

Revision ID: k8b5c0e3f792
Revises: j7a4b9d2e681
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "k8b5c0e3f792"
down_revision = "j7a4b9d2e681"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("site_report_templates", sa.Column("docx_storage_key", sa.String(length=500), nullable=True))
    op.add_column("site_report_templates", sa.Column("docx_filename", sa.String(length=255), nullable=True))
    op.add_column("site_report_templates", sa.Column("docx_placeholders", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("site_report_templates", "docx_placeholders")
    op.drop_column("site_report_templates", "docx_filename")
    op.drop_column("site_report_templates", "docx_storage_key")
