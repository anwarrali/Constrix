"""Voice updates and versioned site report templates.

Revision ID: j7a4b9d2e681
Revises: f2b4d6e8a901
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "j7a4b9d2e681"
down_revision = "f2b4d6e8a901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("voice_analyses", sa.Column("is_saved_update", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("voice_analyses", sa.Column("update_category", sa.String(length=40), nullable=True))
    op.add_column("voice_analyses", sa.Column("saved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("voice_analyses", sa.Column("correction_history", postgresql.JSONB(), nullable=True))
    op.create_index("ix_voice_analyses_is_saved_update", "voice_analyses", ["is_saved_update"])
    op.create_index("ix_voice_analyses_update_category", "voice_analyses", ["update_category"])

    op.create_table(
        "site_report_templates",
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("fields", postgresql.JSONB(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "name", "version", name="uq_site_report_template_version"),
    )
    op.create_index("ix_site_report_templates_company_id", "site_report_templates", ["company_id"])
    op.create_index("ix_site_report_templates_is_active", "site_report_templates", ["is_active"])

    op.add_column("site_reports", sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("site_reports", sa.Column("template_version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("site_reports", sa.Column("template_snapshot", postgresql.JSONB(), nullable=True))
    op.add_column("site_reports", sa.Column("structured_data", postgresql.JSONB(), nullable=True))
    op.add_column("site_reports", sa.Column("source_trace", postgresql.JSONB(), nullable=True))
    op.add_column("site_reports", sa.Column("missing_required_fields", postgresql.JSONB(), nullable=True))
    op.add_column("site_reports", sa.Column("report_version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("site_reports", sa.Column("acknowledged_by_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("site_reports", sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_site_reports_template", "site_reports", "site_report_templates", ["template_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_site_reports_acknowledged_by", "site_reports", "users", ["acknowledged_by_id"], ["id"], ondelete="SET NULL")
    op.create_unique_constraint("uq_site_report_voice_analysis", "site_reports", ["voice_analysis_id"])


def downgrade() -> None:
    op.drop_constraint("uq_site_report_voice_analysis", "site_reports", type_="unique")
    op.drop_constraint("fk_site_reports_acknowledged_by", "site_reports", type_="foreignkey")
    op.drop_constraint("fk_site_reports_template", "site_reports", type_="foreignkey")
    for column in (
        "acknowledged_at", "acknowledged_by_id", "report_version", "missing_required_fields",
        "source_trace", "structured_data", "template_snapshot", "template_version", "template_id",
    ):
        op.drop_column("site_reports", column)
    op.drop_index("ix_site_report_templates_is_active", table_name="site_report_templates")
    op.drop_index("ix_site_report_templates_company_id", table_name="site_report_templates")
    op.drop_table("site_report_templates")
    op.drop_index("ix_voice_analyses_update_category", table_name="voice_analyses")
    op.drop_index("ix_voice_analyses_is_saved_update", table_name="voice_analyses")
    for column in ("correction_history", "saved_at", "update_category", "is_saved_update"):
        op.drop_column("voice_analyses", column)

