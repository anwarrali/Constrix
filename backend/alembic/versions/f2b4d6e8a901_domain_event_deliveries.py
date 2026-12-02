"""Transactional domain-event envelope and durable handler deliveries.

Revision ID: f2b4d6e8a901
Revises: i6f3a9c4d170
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f2b4d6e8a901"
down_revision = "i6f3a9c4d170"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("domain_events", sa.Column(
        "entity_version", sa.String(length=160), nullable=True,
    ))
    op.add_column("domain_events", sa.Column(
        "schema_version", sa.Integer(), server_default="1", nullable=False,
    ))
    op.add_column("domain_events", sa.Column(
        "causation_id", postgresql.UUID(as_uuid=True), nullable=True,
    ))
    op.add_column("domain_events", sa.Column(
        "changed_fields_json", postgresql.JSONB(),
        server_default=sa.text("'[]'::jsonb"), nullable=False,
    ))
    op.add_column("domain_events", sa.Column(
        "sensitivity", sa.String(length=30),
        server_default="PROJECT_INTERNAL", nullable=False,
    ))
    op.create_foreign_key(
        "fk_domain_events_causation_id", "domain_events", "domain_events",
        ["causation_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_domain_events_causation_id", "domain_events", ["causation_id"])

    # The previous application had no durable worker. A historical PENDING row
    # may carry a pre-contract payload and must not be replayed as though it had
    # been emitted under schema version 1. Preserve it for audit explicitly;
    # only events committed after this migration enter the new queue.
    op.execute(sa.text(
        "UPDATE domain_events "
        "SET status = 'LEGACY_SKIPPED', processed_at = COALESCE(processed_at, now()), "
        "error = 'Historical pending event was not replayed during durable-worker rollout' "
        "WHERE status = 'PENDING'"
    ))

    op.create_table(
        "domain_event_deliveries",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("handler_name", sa.String(length=120), nullable=False),
        sa.Column("handler_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="PENDING", nullable=False),
        sa.Column("lease_owner", sa.String(length=160), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_recovery_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.Column("last_error_detail", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["domain_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "event_id", "handler_name", "handler_version",
            name="uq_domain_event_delivery_handler",
        ),
    )
    op.create_index("ix_domain_event_deliveries_event_id", "domain_event_deliveries", ["event_id"])
    op.create_index("ix_domain_event_deliveries_project_id", "domain_event_deliveries", ["project_id"])
    op.create_index("ix_domain_event_deliveries_status", "domain_event_deliveries", ["status"])
    op.create_index(
        "ix_domain_event_delivery_claim", "domain_event_deliveries",
        ["status", "next_attempt_at", "created_at"],
    )
    op.create_index(
        "ix_domain_event_delivery_expired_lease", "domain_event_deliveries",
        ["status", "lease_expires_at"],
    )
    op.create_index(
        "ix_domain_event_delivery_project_status", "domain_event_deliveries",
        ["project_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("domain_event_deliveries")
    op.execute(sa.text(
        "UPDATE domain_events SET status = 'PENDING', processed_at = NULL, error = NULL "
        "WHERE status = 'LEGACY_SKIPPED'"
    ))
    op.drop_index("ix_domain_events_causation_id", table_name="domain_events")
    op.drop_constraint("fk_domain_events_causation_id", "domain_events", type_="foreignkey")
    op.drop_column("domain_events", "sensitivity")
    op.drop_column("domain_events", "changed_fields_json")
    op.drop_column("domain_events", "causation_id")
    op.drop_column("domain_events", "schema_version")
    op.drop_column("domain_events", "entity_version")
