from alembic import op
import sqlalchemy as sa

revision = "a92d4e1f70b3"
down_revision = "f81c3a5d9e64"
branch_labels = None
depends_on = None

CODE = "project.delete"
ROLE_CODES = ("org_admin", "office_director")


def upgrade() -> None:
    connection = op.get_bind()
    result = connection.execute(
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
                    WHERE rp.role_id = r.id
                      AND rp.permission_code = :code
               )
            """
        ),
        {"code": CODE, "role_codes": list(ROLE_CODES)},
    )
    print(f"[{revision}] granted {CODE} to {result.rowcount} role(s)")


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            DELETE FROM role_permissions rp
             USING roles r
             WHERE rp.role_id = r.id
               AND rp.permission_code = :code
               AND r.organization_id IS NULL
               AND r.code = ANY(:role_codes)
            """
        ),
        {"code": CODE, "role_codes": list(ROLE_CODES)},
    )
