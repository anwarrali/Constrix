from alembic import op
import sqlalchemy as sa

revision = "p3a0b5d8e247"
down_revision = "o2f9a4c7d136"
branch_labels = None
depends_on = None

CLIENT_REMOVED = (
    "ai.view_insights", "design_change.view", "document.view", "ifc.view", "issue.view",
)
REVIEWER_KEPT = (
    "task.view", "task.review", "task.comment", "schedule.view", "document.view",
    "ifc.view", "ifc.download", "ifc.compare", "site_report.view",
    "design_change.view", "message.send",
)


def upgrade() -> None:
    bind = op.get_bind()
    removed = bind.execute(
        sa.text(
            """
            DELETE FROM role_permissions rp USING roles r
             WHERE rp.role_id = r.id AND r.is_system AND r.code = 'client_representative'
               AND rp.permission_code = ANY(:codes)
            """
        ),
        {"codes": list(CLIENT_REMOVED)},
    ).rowcount
    trimmed = bind.execute(
        sa.text(
            """
            DELETE FROM role_permissions rp USING roles r
             WHERE rp.role_id = r.id AND r.is_system AND r.code = 'external_reviewer'
               AND NOT (rp.permission_code = ANY(:codes))
            """
        ),
        {"codes": list(REVIEWER_KEPT)},
    ).rowcount
    contractor = bind.execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed, created_at, updated_at)
            SELECT gen_random_uuid(), r.id, 'cost_validation.submit', true, now(), now()
              FROM roles r
             WHERE r.is_system AND r.code = 'contractor_representative'
               AND NOT EXISTS (SELECT 1 FROM role_permissions rp
                                WHERE rp.role_id = r.id AND rp.permission_code = 'cost_validation.submit')
            """
        )
    ).rowcount
    print(f"[{revision}] client grants removed: {removed}; reviewer grants removed: {trimmed}; "
          f"contractor claim grants added: {contractor}")


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, role_id, permission_code, allowed, created_at, updated_at)
            SELECT gen_random_uuid(), r.id, c.code, true, now(), now()
              FROM roles r CROSS JOIN unnest(CAST(:codes AS text[])) AS c(code)
             WHERE r.is_system AND r.code = 'client_representative'
               AND NOT EXISTS (SELECT 1 FROM role_permissions rp
                                WHERE rp.role_id = r.id AND rp.permission_code = c.code)
            """
        ),
        {"codes": list(CLIENT_REMOVED)},
    )
