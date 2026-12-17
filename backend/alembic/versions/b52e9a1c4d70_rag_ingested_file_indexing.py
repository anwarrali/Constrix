from alembic import op
import sqlalchemy as sa

revision = "b52e9a1c4d70"
down_revision = "aa41c7d2e908"
branch_labels = None
depends_on = None

ONE_SOURCE_CONSTRAINT = "ck_document_chunks_exactly_one_source"


def upgrade() -> None:
    op.add_column(
        "ingested_files",
        sa.Column("index_status", sa.String(length=20), nullable=False,
                  server_default="NOT_INDEXED"),
    )
    op.add_column(
        "ingested_files",
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "ingested_files",
        sa.Column("index_error", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_ingested_files_index_status", "ingested_files", ["index_status"])

    op.add_column(
        "document_chunks",
        sa.Column("ingested_file_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_document_chunks_ingested_file_id", "document_chunks", "ingested_files",
        ["ingested_file_id"], ["id"], ondelete="CASCADE",
    )
    op.create_index("ix_document_chunks_ingested_file_id", "document_chunks",
                    ["ingested_file_id"])
    op.create_index("ix_document_chunks_ingested_file_order", "document_chunks",
                    ["ingested_file_id", "chunk_index"])

    op.alter_column("document_chunks", "document_id", existing_type=sa.dialects.postgresql.UUID(),
                    nullable=True)
    op.create_check_constraint(
        ONE_SOURCE_CONSTRAINT, "document_chunks",
        "num_nonnulls(document_id, ingested_file_id) = 1",
    )


def downgrade() -> None:
    op.drop_constraint(ONE_SOURCE_CONSTRAINT, "document_chunks", type_="check")
    op.execute("DELETE FROM document_chunks WHERE document_id IS NULL")
    op.alter_column("document_chunks", "document_id", existing_type=sa.dialects.postgresql.UUID(),
                    nullable=False)

    op.drop_index("ix_document_chunks_ingested_file_order", table_name="document_chunks")
    op.drop_index("ix_document_chunks_ingested_file_id", table_name="document_chunks")
    op.drop_constraint("fk_document_chunks_ingested_file_id", "document_chunks",
                       type_="foreignkey")
    op.drop_column("document_chunks", "ingested_file_id")

    op.drop_index("ix_ingested_files_index_status", table_name="ingested_files")
    op.drop_column("ingested_files", "index_error")
    op.drop_column("ingested_files", "indexed_at")
    op.drop_column("ingested_files", "index_status")
