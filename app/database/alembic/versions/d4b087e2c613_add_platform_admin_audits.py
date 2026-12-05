"""add platform admin audit records

Revision ID: d4b087e2c613
Revises: 3189fb375c24
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4b087e2c613"
down_revision: Union[str, Sequence[str], None] = "8f21c6a9d437"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "platform_admin_bootstrap_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "completed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("target_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "id = 1",
            name="ck_platform_admin_bootstrap_state_singleton",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "platform_admin_audits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("target_user_id", sa.Integer(), nullable=True),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "platform_admin_audit_actor_idx",
        "platform_admin_audits",
        ["actor_user_id"],
    )
    op.create_index(
        "platform_admin_audit_target_idx",
        "platform_admin_audits",
        ["target_user_id"],
    )
    op.create_index(
        "platform_admin_audit_occurred_at_idx",
        "platform_admin_audits",
        ["occurred_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "platform_admin_audit_occurred_at_idx",
        table_name="platform_admin_audits",
    )
    op.drop_index(
        "platform_admin_audit_target_idx",
        table_name="platform_admin_audits",
    )
    op.drop_index(
        "platform_admin_audit_actor_idx",
        table_name="platform_admin_audits",
    )
    op.drop_table("platform_admin_audits")
    op.drop_table("platform_admin_bootstrap_state")
