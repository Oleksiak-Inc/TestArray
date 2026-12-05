"""Move execution state into immutable revisions.

Revision ID: 8f21c6a9d437
Revises: 732083047f44
Create Date: 2026-12-04 09:51:22.209022
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "8f21c6a9d437"
down_revision: Union[str, Sequence[str], None] = "c57a6e2b9d14"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "executions",
        sa.Column(
            "timeline_sequence",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.create_table(
        "execution_revisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("execution_id", sa.Integer(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("timeline_sequence", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("assigned_to", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_by", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by", sa.Integer(), nullable=True),
        sa.Column("status_id", sa.Integer(), nullable=True),
        sa.Column("actual_result", sa.Text(), nullable=True),
        sa.Column(
            "environment",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "valid",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "revision_number > 0",
            name="ck_execution_revision_number",
        ),
        sa.CheckConstraint(
            "timeline_sequence > 0",
            name="ck_execution_revision_timeline_sequence",
        ),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"]),
        sa.ForeignKeyConstraint(["completed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["execution_id"], ["executions.id"]),
        sa.ForeignKeyConstraint(["started_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["status_id"], ["statuses.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "execution_id",
            "revision_number",
            name="uq_execution_revision_number",
        ),
        sa.UniqueConstraint(
            "execution_id",
            "timeline_sequence",
            name="uq_execution_revision_timeline_sequence",
        ),
    )
    op.create_index(
        "execution_revision_execution_timeline_idx",
        "execution_revisions",
        ["execution_id", "timeline_sequence"],
        unique=False,
    )
    op.create_index(
        "execution_revision_execution_created_idx",
        "execution_revisions",
        ["execution_id", "created_at"],
        unique=False,
    )
    op.add_column(
        "attachments",
        sa.Column("attached_sequence", sa.Integer(), nullable=True),
    )

    op.execute(
        sa.text(
            """
            INSERT INTO execution_revisions (
                execution_id,
                revision_number,
                timeline_sequence,
                action,
                created_at,
                created_by,
                assigned_to,
                started_at,
                started_by,
                status_id,
                actual_result,
                environment,
                valid
            )
            SELECT
                e.id,
                1,
                1 + (
                    SELECT COUNT(*)
                    FROM attachments AS existing_attachment
                    WHERE existing_attachment.execution_id = e.id
                ),
                'legacy_snapshot',
                GREATEST(
                    COALESCE(e.updated_at, e.started_at, r.created_at),
                    COALESCE(
                        (
                            SELECT MAX(a.uploaded_at)
                            FROM attachments AS a
                            WHERE a.execution_id = e.id
                        ),
                        r.created_at
                    )
                ),
                COALESCE(e.updated_by, e.started_by, e.created_by),
                e.assigned_to,
                e.started_at,
                e.started_by,
                e.status_id,
                e.actual_result,
                e.environment,
                e.valid
            FROM executions AS e
            JOIN runs AS r ON r.id = e.run_id
            """
        )
    )
    op.execute(
        sa.text(
            """
            WITH attachment_order AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY execution_id
                        ORDER BY uploaded_at, id
                    ) AS sequence_number
                FROM attachments
            )
            UPDATE attachments AS a
            SET attached_sequence = attachment_order.sequence_number
            FROM attachment_order
            WHERE a.id = attachment_order.id
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE executions AS e
            SET timeline_sequence = r.timeline_sequence
            FROM execution_revisions AS r
            WHERE r.execution_id = e.id
              AND r.revision_number = 1
            """
        )
    )
    op.alter_column(
        "attachments",
        "attached_sequence",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_attachment_execution_timeline_sequence",
        "attachments",
        ["execution_id", "attached_sequence"],
    )
    op.create_check_constraint(
        "ck_attachment_attached_sequence",
        "attachments",
        "attached_sequence > 0",
    )
    op.alter_column(
        "executions",
        "timeline_sequence",
        existing_type=sa.Integer(),
        server_default="0",
    )

    op.drop_index("execution_assignee_idx", table_name="executions")
    op.drop_index("execution_status_idx", table_name="executions")
    op.drop_index("execution_updater_idx", table_name="executions")
    op.drop_column("executions", "environment")
    op.drop_column("executions", "started_by")
    op.drop_column("executions", "assigned_to")
    op.drop_column("executions", "updated_by")
    op.drop_column("executions", "status_id")
    op.drop_column("executions", "valid")
    op.drop_column("executions", "actual_result")
    op.drop_column("executions", "started_at")
    op.drop_column("executions", "updated_at")

    op.create_index(
        "attachment_execution_timeline_idx",
        "attachments",
        ["execution_id", "attached_sequence"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_attachment_attached_sequence",
        "attachments",
        type_="check",
    )
    op.drop_constraint(
        "uq_attachment_execution_timeline_sequence",
        "attachments",
        type_="unique",
    )
    op.drop_index(
        "attachment_execution_timeline_idx",
        table_name="attachments",
    )
    op.add_column(
        "executions",
        sa.Column(
            "environment",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "executions",
        sa.Column("started_by", sa.Integer(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("assigned_to", sa.Integer(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("updated_by", sa.Integer(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("status_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column(
            "valid",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "executions",
        sa.Column("actual_result", sa.Text(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "executions_started_by_fkey",
        "executions",
        "users",
        ["started_by"],
        ["id"],
    )
    op.create_foreign_key(
        "executions_assigned_to_fkey",
        "executions",
        "users",
        ["assigned_to"],
        ["id"],
    )
    op.create_foreign_key(
        "executions_updated_by_fkey",
        "executions",
        "users",
        ["updated_by"],
        ["id"],
    )
    op.create_foreign_key(
        "executions_status_id_fkey",
        "executions",
        "statuses",
        ["status_id"],
        ["id"],
    )
    op.execute(
        sa.text(
            """
            UPDATE executions AS e
            SET environment = r.environment,
                started_by = r.started_by,
                assigned_to = r.assigned_to,
                updated_by = r.created_by,
                status_id = r.status_id,
                valid = r.valid,
                actual_result = r.actual_result,
                started_at = r.started_at,
                updated_at = r.created_at
            FROM (
                SELECT DISTINCT ON (execution_id)
                    execution_id,
                    environment,
                    started_by,
                    assigned_to,
                    created_by,
                    status_id,
                    valid,
                    actual_result,
                    started_at,
                    created_at
                FROM execution_revisions
                ORDER BY execution_id, revision_number DESC
            ) AS r
            WHERE e.id = r.execution_id
            """
        )
    )
    op.drop_column("attachments", "attached_sequence")
    op.drop_column("executions", "timeline_sequence")
    op.drop_index(
        "execution_revision_execution_created_idx",
        table_name="execution_revisions",
    )
    op.drop_index(
        "execution_revision_execution_timeline_idx",
        table_name="execution_revisions",
    )
    op.drop_table("execution_revisions")
    op.create_index(
        "execution_assignee_idx",
        "executions",
        ["assigned_to"],
        unique=False,
    )
    op.create_index(
        "execution_status_idx",
        "executions",
        ["status_id"],
        unique=False,
    )
    op.create_index(
        "execution_updater_idx",
        "executions",
        ["updated_by"],
        unique=False,
    )
