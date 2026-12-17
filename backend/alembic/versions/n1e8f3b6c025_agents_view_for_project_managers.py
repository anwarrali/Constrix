from alembic import op
import sqlalchemy as sa

revision = "n1e8f3b6c025"
down_revision = "m0d7e2a5b914"
branch_labels = None
depends_on = None

CODE = "agents.view"
ROLE_CODE = "project_manager"


def upgrade() -> None:
    result = op.get_bind().execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed,
                                          created_at, updated_at)
            SELECT gen_random_uuid(), r.id, :code, true, now(), now()
              FROM roles r
             WHERE r.code = :role
               AND NOT EXISTS (
                   SELECT 1 FROM role_permissions rp
                    WHERE rp.role_id = r.id AND rp.permission_code = :code
               )
            """
        ),
        {"code": CODE, "role": ROLE_CODE},
    )
    print(f"[{revision}] granted {CODE} to {result.rowcount} project manager role(s)")


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            DELETE FROM role_permissions rp
             USING roles r
             WHERE rp.role_id = r.id AND r.code = :role AND rp.permission_code = :code
            """
        ),
        {"code": CODE, "role": ROLE_CODE},
    )
