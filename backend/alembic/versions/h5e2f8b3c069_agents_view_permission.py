from alembic import op
import sqlalchemy as sa

revision = "h5e2f8b3c069"
down_revision = "g4d1e7a2b958"
branch_labels = None
depends_on = None

CODE = "agents.view"
ROLE_CODES = ("org_admin",)


def upgrade() -> None:
    result = op.get_bind().execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed,
                                          created_at, updated_at)
            SELECT gen_random_uuid(), r.id, :code, true, now(), now()
              FROM roles r
             WHERE r.organization_id IS NULL
               AND r.code = ANY(:role_codes)
               AND NOT EXISTS (
                   SELECT 1 FROM role_permissions rp
                    WHERE rp.role_id = r.id AND rp.permission_code = :code
               )
            """
        ),
        {"code": CODE, "role_codes": list(ROLE_CODES)},
    )
    print(f"[{revision}] granted {CODE} to {result.rowcount} role(s)")


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM role_permissions WHERE permission_code = :code"),
        {"code": CODE},
    )
    op.get_bind().execute(
        sa.text("DELETE FROM user_permission_overrides WHERE permission_code = :code"),
        {"code": CODE},
    )
