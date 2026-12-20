from alembic import op
import sqlalchemy as sa

revision = "o2f9a4c7d136"
down_revision = "n1e8f3b6c025"
branch_labels = None
depends_on = None

CODE = "cost_validation.submit"
ROLE_CODES = ("site_engineer", "project_manager")


def upgrade() -> None:
    result = op.get_bind().execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed,
                                          created_at, updated_at)
            SELECT gen_random_uuid(), r.id, :code, true, now(), now()
              FROM roles r
             WHERE r.code = ANY(:roles)
               AND NOT EXISTS (
                   SELECT 1 FROM role_permissions rp
                    WHERE rp.role_id = r.id AND rp.permission_code = :code
               )
            """
        ),
        {"code": CODE, "roles": list(ROLE_CODES)},
    )
    print(f"[{revision}] granted {CODE} to {result.rowcount} role(s)")


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            DELETE FROM role_permissions rp
             USING roles r
             WHERE rp.role_id = r.id AND r.code = ANY(:roles) AND rp.permission_code = :code
            """
        ),
        {"code": CODE, "roles": list(ROLE_CODES)},
    )
