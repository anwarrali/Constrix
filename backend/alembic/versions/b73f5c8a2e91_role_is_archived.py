from alembic import op
import sqlalchemy as sa

revision = "b73f5c8a2e91"
down_revision = "a92d4e1f70b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "roles",
        sa.Column(
            "is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    result = op.get_bind().execute(
        sa.text("UPDATE roles SET is_archived = true WHERE legacy_role IS NULL")
    )
    print(f"[{revision}] marked {result.rowcount} role(s) archived")


def downgrade() -> None:
    op.drop_column("roles", "is_archived")
