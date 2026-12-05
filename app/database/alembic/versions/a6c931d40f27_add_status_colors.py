"""add status colors

Revision ID: a6c931d40f27
Revises: 732083047f44
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6c931d40f27"
down_revision: Union[str, Sequence[str], None] = "732083047f44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "statuses",
        sa.Column("background_color", sa.String(length=7), nullable=True),
    )
    op.add_column(
        "statuses",
        sa.Column("detail_color", sa.String(length=7), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("statuses", "detail_color")
    op.drop_column("statuses", "background_color")
