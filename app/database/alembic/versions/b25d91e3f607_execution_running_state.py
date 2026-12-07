"""add running and descriptive state to execution revisions

Revision ID: b25d91e3f607
Revises: d4b087e2c613
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b25d91e3f607"
down_revision: Union[str, Sequence[str], None] = "d4b087e2c613"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "execution_revisions",
        sa.Column(
            "running",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "execution_revisions",
        sa.Column(
            "state",
            sa.String(length=255),
            server_default=sa.text("'Not started'"),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE execution_revisions AS er
            SET
                running = (
                    er.started_at IS NOT NULL
                    AND er.completed_at IS NULL
                    AND er.valid
                    AND r.started_at IS NOT NULL
                    AND (r.done_at IS NULL OR er.created_at < r.done_at)
                ),
                state = CASE
                    WHEN er.completed_at IS NOT NULL THEN 'Completed'
                    WHEN NOT er.valid AND er.started_at IS NOT NULL THEN 'Invalidated'
                    WHEN r.done_at IS NOT NULL
                        AND er.started_at IS NOT NULL
                        AND er.created_at >= r.done_at
                        THEN 'Run closed'
                    WHEN er.started_at IS NOT NULL THEN 'In progress'
                    ELSE 'Not started'
                END
            FROM executions AS e
            JOIN runs AS r ON r.id = e.run_id
            WHERE e.id = er.execution_id
            """
        )
    )
    op.execute(
        sa.text(
            """
            WITH latest_revisions AS (
                SELECT DISTINCT ON (execution_id) *
                FROM execution_revisions
                ORDER BY execution_id, revision_number DESC
            )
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
                completed_at,
                completed_by,
                running,
                state,
                status_id,
                actual_result,
                environment,
                valid
            )
            SELECT
                latest.execution_id,
                latest.revision_number + 1,
                e.timeline_sequence + 1,
                'run_closed',
                r.done_at,
                COALESCE(r.done_by, latest.created_by),
                latest.assigned_to,
                latest.started_at,
                latest.started_by,
                latest.completed_at,
                latest.completed_by,
                false,
                'Run closed',
                latest.status_id,
                latest.actual_result,
                latest.environment,
                latest.valid
            FROM latest_revisions AS latest
            JOIN executions AS e ON e.id = latest.execution_id
            JOIN runs AS r ON r.id = e.run_id
            WHERE r.done_at IS NOT NULL
              AND latest.running
              AND latest.completed_at IS NULL
              AND latest.valid
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE executions AS e
            SET timeline_sequence = (
                SELECT MAX(er.timeline_sequence)
                FROM execution_revisions AS er
                WHERE er.execution_id = e.id
            )
            FROM runs AS r
            WHERE r.id = e.run_id
              AND r.done_at IS NOT NULL
              AND EXISTS (
                  SELECT 1
                  FROM execution_revisions AS current_revision
                  WHERE current_revision.execution_id = e.id
                    AND current_revision.action = 'run_closed'
                    AND current_revision.created_at = r.done_at
                    AND current_revision.revision_number = (
                        SELECT MAX(er.revision_number)
                        FROM execution_revisions AS er
                        WHERE er.execution_id = e.id
                    )
              )
            """
        )
    )


def downgrade() -> None:
    op.drop_column("execution_revisions", "state")
    op.drop_column("execution_revisions", "running")
