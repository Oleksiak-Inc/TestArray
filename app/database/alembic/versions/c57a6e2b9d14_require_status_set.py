"""require every status to belong to one status set

Revision ID: c57a6e2b9d14
Revises: 3189fb375c24
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c57a6e2b9d14"
down_revision: Union[str, Sequence[str], None] = "3189fb375c24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    unassigned_statuses = connection.execute(
        sa.text("SELECT COUNT(*) FROM statuses WHERE status_set_id IS NULL")
    ).scalar_one()
    if unassigned_statuses:
        raise RuntimeError(
            "Cannot require status-set ownership while unassigned statuses "
            f"exist ({unassigned_statuses}). Resolve these records before "
            "applying this migration."
        )

    op.alter_column(
        "statuses",
        "status_set_id",
        existing_type=sa.Integer(),
        nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "statuses",
        "status_set_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
