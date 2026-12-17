from alembic import op

revision = "cb5b61953ad8"
down_revision = "cff92f4479c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_notifications_project_id", "notifications", ["project_id"])
    op.create_index("ix_ifc_comparisons_project_id", "ifc_comparisons", ["project_id"])
    op.create_index("ix_ai_insight_sources_project_id", "ai_insight_sources", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_insight_sources_project_id", table_name="ai_insight_sources")
    op.drop_index("ix_ifc_comparisons_project_id", table_name="ifc_comparisons")
    op.drop_index("ix_notifications_project_id", table_name="notifications")
