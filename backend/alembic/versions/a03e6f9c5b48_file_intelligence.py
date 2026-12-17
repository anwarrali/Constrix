from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a03e6f9c5b48"
down_revision = "f92d5e8b4a37"
branch_labels = None
depends_on = None

NEW_TYPES = ("BOQ", "SCHEDULE", "TECHNICAL")


def upgrade() -> None:
    for value in NEW_TYPES:
        op.execute(f"ALTER TYPE document_type ADD VALUE IF NOT EXISTS '{value}'")
    op.add_column("documents", sa.Column("detected_format", sa.String(length=40), nullable=True))
    op.add_column("documents", sa.Column("suggested_document_type", sa.String(length=40), nullable=True))
    op.add_column(
        "documents",
        sa.Column("classification_json", postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default="{}"),
    )
    op.create_index("ix_documents_detected_format", "documents", ["detected_format"])
    op.create_index("ix_documents_suggested_document_type", "documents", ["suggested_document_type"])


def downgrade() -> None:
    op.drop_index("ix_documents_suggested_document_type", table_name="documents")
    op.drop_index("ix_documents_detected_format", table_name="documents")
    op.drop_column("documents", "classification_json")
    op.drop_column("documents", "suggested_document_type")
    op.drop_column("documents", "detected_format")
