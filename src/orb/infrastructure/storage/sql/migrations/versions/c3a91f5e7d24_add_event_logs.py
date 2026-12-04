"""add the event_logs table

Stores the diagnostic lifecycle event log of requests and machines. The table is
new, so existing data is untouched and the downgrade only drops the log. A
database whose tables were created from the model at startup already has the
table, so the upgrade leaves an existing table alone.

Revision ID: c3a91f5e7d24
Revises: b7d41c9e2a60
Create Date: 2026-12-02

"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

# Alembic reads these module globals by name (see the earlier migrations).
revision: str = "c3a91f5e7d24"
down_revision: str | Sequence[str] | None = "b7d41c9e2a60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the event_logs table and its indexes unless startup already did."""
    if "event_logs" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "event_logs",
        sa.Column("event_id", sa.String(255), primary_key=True),
        sa.Column("subject_type", sa.String(20), nullable=False),
        sa.Column("subject_id", sa.String(255), nullable=False),
        sa.Column("occurred_at", sa.String(40), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("old_status", sa.String(50), nullable=True),
        sa.Column("new_status", sa.String(50), nullable=True),
        sa.Column("reason", sa.Text, nullable=True),
        sa.Column("details", sa.Text, nullable=True),
    )
    op.create_index(
        "ix_event_logs_subject", "event_logs", ["subject_type", "subject_id", "occurred_at"]
    )
    op.create_index("ix_event_logs_occurred_at", "event_logs", ["occurred_at"])


def downgrade() -> None:
    """Drop the event_logs table."""
    op.drop_index("ix_event_logs_occurred_at", table_name="event_logs")
    op.drop_index("ix_event_logs_subject", table_name="event_logs")
    op.drop_table("event_logs")
