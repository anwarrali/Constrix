import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "ad31b9c6d032"
down_revision = "ac30a8f5c921"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_insights",
        sa.Column("message_params_json", postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("ai_insights", "message_params_json")
