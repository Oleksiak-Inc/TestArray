"""add request events

Revision ID: 3189fb375c24
Revises: a6c931d40f27
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3189fb375c24"
down_revision: Union[str, Sequence[str], None] = "a6c931d40f27"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "request_events",
        sa.Column("request_id", sa.String(length=36), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("route", sa.String(length=512), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("logger_duration_ms", sa.Float(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "request_events_occurred_at_idx",
        "request_events",
        ["occurred_at"],
    )
    op.create_index(
        "request_events_session_id_idx",
        "request_events",
        ["session_id"],
    )


def downgrade() -> None:
    op.drop_index("request_events_session_id_idx", table_name="request_events")
    op.drop_index("request_events_occurred_at_idx", table_name="request_events")
    op.drop_table("request_events")
