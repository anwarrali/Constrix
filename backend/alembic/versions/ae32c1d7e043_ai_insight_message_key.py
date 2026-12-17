import sqlalchemy as sa
from alembic import op

revision = "ae32c1d7e043"
down_revision = "ad31b9c6d032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_insights", sa.Column("message_key", sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_insights", "message_key")
