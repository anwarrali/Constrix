from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d88f3a1b6c72"
down_revision = "c87g2b4d0f69"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()


    device_platform = postgresql.ENUM(
        "ANDROID", "IOS", "WEB", name="device_platform", create_type=False
    )
    device_platform.create(bind, checkfirst=True)

    op.create_table(
        "device_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token", sa.String(512), nullable=False),
        sa.Column("platform", device_platform, nullable=False),
        sa.Column("device_id", sa.String(200), nullable=True),
        sa.Column("device_name", sa.String(200), nullable=True),
        sa.Column("app_version", sa.String(50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
        sa.Column("deactivated_reason", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_device_tokens_user_id", "device_tokens", ["user_id"])
    op.create_index("ix_device_tokens_user_active", "device_tokens", ["user_id", "is_active"])
    op.create_index("ix_device_tokens_token", "device_tokens", ["token"], unique=True)
    op.create_index("ix_device_tokens_device_id", "device_tokens", ["device_id"])

    op.add_column("notifications", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("notifications", "read_at")
    op.drop_index("ix_device_tokens_device_id", table_name="device_tokens")
    op.drop_index("ix_device_tokens_token", table_name="device_tokens")
    op.drop_index("ix_device_tokens_user_active", table_name="device_tokens")
    op.drop_index("ix_device_tokens_user_id", table_name="device_tokens")
    op.drop_table("device_tokens")
    postgresql.ENUM(name="device_platform").drop(op.get_bind(), checkfirst=True)
