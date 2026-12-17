from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d74ab3c6f92a"
down_revision = "c63fa2b5e819"
branch_labels = None
depends_on = None

ACTIVE_JOB_INDEX = "ix_rag_index_jobs_one_active_per_project"


def upgrade() -> None:
    for table in ("documents", "ingested_files"):
        op.add_column(
            table,
            sa.Column("index_started_at", sa.DateTime(timezone=True), nullable=True),
        )

    op.create_table(
        "rag_index_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False, server_default="STALE"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="QUEUED"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("total_sources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_sources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("succeeded_sources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_sources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_sources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding_model", sa.String(length=100), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("failure_code", sa.String(length=60), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_rag_index_jobs_project_id", "rag_index_jobs", ["project_id"])
    op.create_index("ix_rag_index_jobs_status", "rag_index_jobs", ["status"])
    op.create_index("ix_rag_index_jobs_project_created", "rag_index_jobs",
                    ["project_id", "created_at"])
    op.create_index(
        ACTIVE_JOB_INDEX, "rag_index_jobs", ["project_id"], unique=True,
        postgresql_where=sa.text("status IN ('QUEUED', 'RUNNING')"),
    )


def downgrade() -> None:
    op.drop_index(ACTIVE_JOB_INDEX, table_name="rag_index_jobs")
    op.drop_index("ix_rag_index_jobs_project_created", table_name="rag_index_jobs")
    op.drop_index("ix_rag_index_jobs_status", table_name="rag_index_jobs")
    op.drop_index("ix_rag_index_jobs_project_id", table_name="rag_index_jobs")
    op.drop_table("rag_index_jobs")

    for table in ("documents", "ingested_files"):
        op.drop_column(table, "index_started_at")
