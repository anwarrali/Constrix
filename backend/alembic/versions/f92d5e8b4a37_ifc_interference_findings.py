from alembic import op
import sqlalchemy as sa

revision = "f92d5e8b4a37"
down_revision = "e91c4d7a3f26"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ifc_coordination_findings",
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1"),
    )
    op.add_column("ifc_coordination_findings", sa.Column("storey", sa.String(length=250), nullable=True))
    op.add_column("ifc_coordination_findings", sa.Column("space", sa.String(length=250), nullable=True))
    op.create_index(
        "ix_ifc_finding_version_severity_confidence",
        "ifc_coordination_findings",
        ["version_id", "severity", "confidence"],
    )


def downgrade() -> None:
    op.drop_index("ix_ifc_finding_version_severity_confidence", table_name="ifc_coordination_findings")
    op.drop_column("ifc_coordination_findings", "space")
    op.drop_column("ifc_coordination_findings", "storey")
    op.drop_column("ifc_coordination_findings", "confidence")
