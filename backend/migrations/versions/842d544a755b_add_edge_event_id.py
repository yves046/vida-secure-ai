"""Add unique EDGE event identifier to incidents.

Revision ID: 842d544a755b
Revises: 04a4ac8f130a
"""

from alembic import op
import sqlalchemy as sa

revision = "842d544a755b"
down_revision = "04a4ac8f130a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("edge_event_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_incidents_edge_event_id",
        "incidents",
        ["edge_event_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_incidents_edge_event_id",
        table_name="incidents",
    )
    op.drop_column("incidents", "edge_event_id")
