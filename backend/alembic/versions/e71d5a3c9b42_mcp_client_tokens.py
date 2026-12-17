from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e71d5a3c9b42"
down_revision = "d74ab3c6f92a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_client_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("prefix", sa.String(length=24), nullable=False),
        sa.Column("scopes", sa.String(length=200), nullable=False,
                  server_default="mcp:read"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_mcp_client_tokens_hash", "mcp_client_tokens",
                    ["token_hash"], unique=True)
    op.create_index("ix_mcp_client_tokens_user", "mcp_client_tokens",
                    ["user_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_mcp_client_tokens_user", table_name="mcp_client_tokens")
    op.drop_index("ix_mcp_client_tokens_hash", table_name="mcp_client_tokens")
    op.drop_table("mcp_client_tokens")
