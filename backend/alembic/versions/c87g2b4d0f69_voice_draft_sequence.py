import sqlalchemy as sa
from alembic import op

revision = "c87g2b4d0f69"
down_revision = "b76f1a3c9e58"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "voice_action_drafts",
        sa.Column("sequence", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        UPDATE voice_action_drafts
        SET sequence = COALESCE(
            NULLIF(substring(client_action_id from '^a([0-9]+)-'), '')::int - 1,
            0
        )
        """
    )
    op.create_index(
        "ix_voice_action_drafts_analysis_sequence",
        "voice_action_drafts",
        ["voice_analysis_id", "sequence"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_voice_action_drafts_analysis_sequence",
        table_name="voice_action_drafts",
    )
    op.drop_column("voice_action_drafts", "sequence")
