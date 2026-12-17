from alembic import op
import sqlalchemy as sa

revision = "c84d6e2f1a37"
down_revision = "b73f5c8a2e91"
branch_labels = None
depends_on = None

CODE = "message.broadcast"
LEGACY_VALUES = ("ADMIN", "PROJECT_MANAGER")


def upgrade() -> None:
    connection = op.get_bind()
    result = connection.execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed,
                                          created_at, updated_at)
            SELECT gen_random_uuid(), r.id, :code, true, now(), now()
              FROM roles r
             WHERE r.legacy_role = ANY(:legacy_values)
               AND NOT EXISTS (
                   SELECT 1 FROM role_permissions rp
                    WHERE rp.role_id = r.id
                      AND rp.permission_code = :code
               )
            """
        ),
        {"code": CODE, "legacy_values": list(LEGACY_VALUES)},
    )
    print(f"[{revision}] granted {CODE} to {result.rowcount} role(s)")


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
        {"code": CODE},
    )
