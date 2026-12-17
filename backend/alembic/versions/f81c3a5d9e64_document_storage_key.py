from alembic import op
import sqlalchemy as sa

revision = "f81c3a5d9e64"
down_revision = "e71d5a3c9b42"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_documents_storage_key"


def upgrade() -> None:
    op.add_column("documents", sa.Column("storage_key", sa.String(length=500), nullable=True))
    op.create_index(INDEX_NAME, "documents", ["storage_key"])


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="documents")
    op.drop_column("documents", "storage_key")
