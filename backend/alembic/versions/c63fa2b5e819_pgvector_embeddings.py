from alembic import op
import sqlalchemy as sa

revision = "c63fa2b5e819"
down_revision = "b52e9a1c4d70"
branch_labels = None
depends_on = None

DIMENSIONS = 1536

HNSW_INDEX = "ix_document_chunks_embedding_hnsw"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        f"ALTER TABLE document_chunks ADD COLUMN embedding_vector vector({DIMENSIONS})"
    )

    op.execute(
        f"""
        UPDATE document_chunks
           SET embedding_vector = embedding::text::vector
         WHERE jsonb_array_length(embedding) = {DIMENSIONS}
        """
    )

    op.execute(
        f"""
        DO $$
        DECLARE stale integer;
        BEGIN
            SELECT count(*) INTO stale
              FROM document_chunks WHERE embedding_vector IS NULL;
            IF stale > 0 THEN
                RAISE NOTICE
                    'Deleting % chunk(s) whose embedding is not {DIMENSIONS} '
                    'dimensions. These were already unretrievable; re-index '
                    'their document or file to restore them.', stale;
            END IF;
        END $$;
        """
    )
    op.execute("DELETE FROM document_chunks WHERE embedding_vector IS NULL")

    op.drop_column("document_chunks", "embedding")
    op.alter_column("document_chunks", "embedding_vector", new_column_name="embedding")
    op.alter_column("document_chunks", "embedding", nullable=False)

    op.execute(
        f"CREATE INDEX {HNSW_INDEX} ON document_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {HNSW_INDEX}")

    op.add_column(
        "document_chunks",
        sa.Column("embedding_jsonb", sa.dialects.postgresql.JSONB(), nullable=True),
    )
    op.execute("UPDATE document_chunks SET embedding_jsonb = embedding::text::jsonb")

    op.drop_column("document_chunks", "embedding")
    op.alter_column("document_chunks", "embedding_jsonb", new_column_name="embedding")
    op.alter_column("document_chunks", "embedding", nullable=False)
