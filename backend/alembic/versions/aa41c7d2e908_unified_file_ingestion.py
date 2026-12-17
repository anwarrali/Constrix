from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "aa41c7d2e908"
down_revision = "f59d2c8e4a13"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ingested_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("normalized_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=150), nullable=True),
        sa.Column("detected_format", sa.String(length=40), nullable=True),
        sa.Column("file_category", sa.String(length=30), nullable=False, server_default="OTHER"),
        sa.Column("document_kind", sa.String(length=40), nullable=True),
        sa.Column("classification_json", postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default="{}"),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("duplicate_of_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="UPLOADED"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processor_name", sa.String(length=60), nullable=True),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default="{}"),
        sa.Column("source_entity_type", sa.String(length=40), nullable=True),
        sa.Column("source_entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_file_id"], ["ingested_files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["duplicate_of_id"], ["ingested_files.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("storage_key", name="uq_ingested_files_storage_key"),
    )
    op.create_index("ix_ingested_files_project_id", "ingested_files", ["project_id"])
    op.create_index("ix_ingested_files_parent_file_id", "ingested_files", ["parent_file_id"])
    op.create_index("ix_ingested_files_detected_format", "ingested_files", ["detected_format"])
    op.create_index("ix_ingested_files_document_kind", "ingested_files", ["document_kind"])
    op.create_index("ix_ingested_files_status", "ingested_files", ["status"])
    op.create_index("ix_ingested_files_project_status", "ingested_files",
                    ["project_id", "status"])
    op.create_index("ix_ingested_files_project_category", "ingested_files",
                    ["project_id", "file_category"])
    op.create_index("ix_ingested_files_project_checksum", "ingested_files",
                    ["project_id", "checksum_sha256"])
    op.create_index("ix_ingested_files_source", "ingested_files",
                    ["source_entity_type", "source_entity_id"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False, server_default="PROCESS"),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="QUEUED"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("failure_code", sa.String(length=60), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["file_id"], ["ingested_files.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("file_id", "job_type", "idempotency_key",
                            name="uq_ingestion_job_idempotency"),
    )
    op.create_index("ix_ingestion_jobs_file_id", "ingestion_jobs", ["file_id"])
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ingestion_jobs_status", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_file_id", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")

    for name in (
        "ix_ingested_files_source",
        "ix_ingested_files_project_checksum",
        "ix_ingested_files_project_category",
        "ix_ingested_files_project_status",
        "ix_ingested_files_status",
        "ix_ingested_files_document_kind",
        "ix_ingested_files_detected_format",
        "ix_ingested_files_parent_file_id",
        "ix_ingested_files_project_id",
    ):
        op.drop_index(name, table_name="ingested_files")
    op.drop_table("ingested_files")
