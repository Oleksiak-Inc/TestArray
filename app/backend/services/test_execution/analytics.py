from collections.abc import Mapping
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause

from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_execution.analytics import (
    CategoryExecutionAggregateResponse,
    EnvironmentExecutionAggregateResponse,
    ExecutionStatusCountResponse,
    ExecutionStatusSetCountResponse,
    ExecutionTimingCoverageResponse,
    ProjectRunUserAggregateResponse,
    RunCategoryAggregateResponse,
    RunEnvironmentAggregateResponse,
    UserRunExecutionAggregateResponse,
)
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
    ProjectPermissionQueries,
)


_RUN_ANALYTICS_CTES = """
WITH readable_projects AS (
    SELECT DISTINCT pm.project_id
    FROM project_members pm
    JOIN project_roles pr ON pr.id = pm.role_id
    JOIN project_role_permissions prp ON prp.role_id = pr.id
    JOIN project_permissions pp ON pp.id = prp.permission_id
    WHERE pm.user_id = :user_id
      AND pp.code = :project_permission_code
),
readable_catalog_projects AS (
    SELECT DISTINCT pm.project_id
    FROM project_members pm
    JOIN project_roles pr ON pr.id = pm.role_id
    JOIN project_role_permissions prp ON prp.role_id = pr.id
    JOIN project_permissions pp ON pp.id = prp.permission_id
    WHERE pm.user_id = :user_id
      AND pp.code = :catalog_permission_code
),
visible_categories AS (
    SELECT c.id AS category_id
    FROM categories c
    JOIN test_suites ts ON ts.id = c.test_suite_id
    WHERE ts.active
      AND (
          ts.project_id IS NULL
          OR ts.project_id IN (
              SELECT project_id FROM readable_catalog_projects
          )
      )
),
selected_runs AS (
    SELECT id AS run_id, project_id, name AS run_name, started_at, done_at
    FROM runs
    WHERE project_id IN (SELECT project_id FROM readable_projects)
      AND (CAST(:project_id AS INTEGER) IS NULL
           OR project_id = CAST(:project_id AS INTEGER))
      AND (CAST(:run_id AS INTEGER) IS NULL
           OR id = CAST(:run_id AS INTEGER))
),
run_executions AS (
    SELECT
        r.run_id,
        r.project_id,
        r.run_name,
        r.started_at AS run_started_at,
        r.done_at AS run_done_at,
        e.id AS execution_id,
        v.status_set_id,
        v.environment_shape_id,
        c.id AS category_id,
        c.name AS category_name,
        ts.id AS suite_id,
        ts.name AS suite_name
    FROM selected_runs r
    LEFT JOIN executions e ON e.run_id = r.run_id
    LEFT JOIN test_case_versions v ON v.id = e.test_case_version_id
    LEFT JOIN test_cases tc ON tc.id = v.test_case_id
    LEFT JOIN categories c ON c.id = tc.category_id
    LEFT JOIN test_suites ts ON ts.id = c.test_suite_id
),
revision_rows AS (
    SELECT
        b.*,
        er.revision_number,
        er.action,
        er.created_at AS revision_created_at,
        er.running,
        er.started_at,
        er.completed_at,
        er.status_id,
        er.assigned_to,
        er.environment,
        lag(er.running) OVER (
            PARTITION BY b.run_id, b.execution_id
            ORDER BY er.revision_number
        ) AS previous_running,
        max(CASE WHEN er.started_at IS NOT NULL THEN 1 ELSE 0 END) OVER (
            PARTITION BY b.run_id, b.execution_id
            ORDER BY er.revision_number
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS started_before,
        row_number() OVER (
            PARTITION BY b.run_id, b.execution_id
            ORDER BY er.revision_number DESC
        ) AS latest_rank
    FROM run_executions b
    LEFT JOIN execution_revisions er ON er.execution_id = b.execution_id
),
transition_rows AS (
    SELECT
        r.*,
        CASE
            WHEN revision_number IS NOT NULL
             AND running
             AND NOT coalesce(previous_running, false)
            THEN 1 ELSE 0
        END AS starts_active_interval,
        CASE
            WHEN revision_number IS NOT NULL
             AND coalesce(previous_running, false)
             AND NOT running
            THEN 1 ELSE 0
        END AS ends_active_interval,
        CASE
            WHEN revision_number IS NOT NULL
             AND running
             AND NOT coalesce(previous_running, false)
            THEN CASE
                WHEN coalesce(started_before, 0) = 0 THEN started_at
                ELSE revision_created_at
            END
        END AS active_interval_start,
        CASE
            WHEN revision_number IS NOT NULL
             AND coalesce(previous_running, false)
             AND NOT running
            THEN CASE
                WHEN action = 'completed' AND completed_at IS NOT NULL
                THEN completed_at
                ELSE revision_created_at
            END
        END AS active_interval_end,
        sum(
            CASE
                WHEN revision_number IS NOT NULL
                 AND running
                 AND NOT coalesce(previous_running, false)
                THEN 1 ELSE 0
            END
        ) OVER (
            PARTITION BY run_id, execution_id
            ORDER BY revision_number
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS active_interval_group
    FROM revision_rows r
),
revision_facts AS (
    SELECT
        run_id,
        execution_id,
        count(revision_number) AS revision_count,
        bool_or(started_at IS NOT NULL OR running) AS has_started_or_running,
        bool_or(
            starts_active_interval = 1
            AND active_interval_start IS NULL
        ) AS has_invalid_interval_start,
        bool_or(
            revision_number = 1
            AND action = 'legacy_snapshot'
            AND started_at IS NOT NULL
        ) AS has_legacy_started_snapshot,
        bool_or(latest_rank = 1 AND running) AS latest_running
    FROM transition_rows
    WHERE execution_id IS NOT NULL
    GROUP BY run_id, execution_id
),
latest_revisions AS (
    SELECT *
    FROM revision_rows
    WHERE latest_rank = 1
),
execution_data AS (
    SELECT
        b.*,
        coalesce(f.revision_count, 0) AS revision_count,
        coalesce(f.latest_running, false) AS latest_running,
        l.action AS latest_action,
        l.completed_at AS latest_completed_at,
        l.status_id AS latest_status_id,
        l.assigned_to AS latest_assigned_to,
        CASE
            WHEN jsonb_typeof(l.environment) = 'null' THEN NULL
            ELSE l.environment
        END AS latest_environment,
        CASE
            WHEN coalesce(f.revision_count, 0) = 0 THEN false
            WHEN b.run_started_at IS NULL
            THEN NOT coalesce(f.has_started_or_running, false)
            ELSE NOT coalesce(f.has_invalid_interval_start, false)
             AND NOT coalesce(f.has_legacy_started_snapshot, false)
        END AS timing_usable
    FROM run_executions b
    LEFT JOIN revision_facts f
      ON f.run_id = b.run_id AND f.execution_id = b.execution_id
    LEFT JOIN latest_revisions l
      ON l.run_id = b.run_id AND l.execution_id = b.execution_id
    WHERE b.execution_id IS NOT NULL
),
activity AS (
    SELECT *
    FROM execution_data
    WHERE (
        CAST(:completed_from AS DATE) IS NULL
        AND CAST(:completed_to AS DATE) IS NULL
    ) OR (
        latest_completed_at IS NOT NULL
        AND (
            CAST(:completed_from AS DATE) IS NULL
            OR timezone('UTC', latest_completed_at)::date
                >= CAST(:completed_from AS DATE)
        )
        AND (
            CAST(:completed_to AS DATE) IS NULL
            OR timezone('UTC', latest_completed_at)::date
                <= CAST(:completed_to AS DATE)
        )
    )
),
interval_groups AS (
    SELECT
        run_id,
        execution_id,
        active_interval_group,
        min(active_interval_start) FILTER (
            WHERE starts_active_interval = 1
        ) AS interval_start,
        max(active_interval_end) FILTER (
            WHERE ends_active_interval = 1
        ) AS interval_end
    FROM transition_rows
    WHERE execution_id IS NOT NULL
      AND active_interval_group > 0
    GROUP BY run_id, execution_id, active_interval_group
),
raw_intervals AS (
    SELECT
        d.run_id,
        d.execution_id,
        d.latest_assigned_to AS assigned_to,
        greatest(g.interval_start, d.run_started_at) AS interval_start,
        least(
            coalesce(g.interval_end, coalesce(d.run_done_at, :query_time)),
            coalesce(d.run_done_at, :query_time)
        ) AS interval_end
    FROM interval_groups g
    JOIN execution_data d
      ON d.run_id = g.run_id AND d.execution_id = g.execution_id
    WHERE d.timing_usable
      AND d.run_started_at IS NOT NULL
      AND g.interval_start IS NOT NULL
),
clipped_intervals AS (
    SELECT *
    FROM raw_intervals
    WHERE interval_end > interval_start
),
activity_intervals AS (
    SELECT i.*
    FROM clipped_intervals i
    JOIN activity a
      ON a.run_id = i.run_id AND a.execution_id = i.execution_id
),
activity_facts AS (
    SELECT
        run_id,
        count(*) AS activity_count,
        count(*) FILTER (WHERE latest_completed_at IS NOT NULL)
            AS done_execution_count,
        count(*) FILTER (WHERE timing_usable) AS usable_execution_count,
        bool_or(
            timing_usable
            AND latest_running
            AND run_done_at IS NULL
        ) AS timing_provisional
    FROM activity
    GROUP BY run_id
),
run_effort AS (
    SELECT
        run_id,
        sum(extract(epoch FROM interval_end - interval_start))
            AS total_effort_seconds
    FROM activity_intervals
    GROUP BY run_id
),
ordered_run_intervals AS (
    SELECT
        i.*,
        max(interval_end) OVER (
            PARTITION BY run_id
            ORDER BY interval_start, interval_end
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS previous_interval_end
    FROM activity_intervals i
),
run_interval_islands AS (
    SELECT
        i.*,
        sum(
            CASE
                WHEN previous_interval_end IS NULL
                  OR interval_start > previous_interval_end
                THEN 1 ELSE 0
            END
        ) OVER (
            PARTITION BY run_id
            ORDER BY interval_start, interval_end
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS island_id
    FROM ordered_run_intervals i
),
merged_run_intervals AS (
    SELECT run_id, island_id, min(interval_start) AS interval_start,
           max(interval_end) AS interval_end
    FROM run_interval_islands
    GROUP BY run_id, island_id
),
run_span AS (
    SELECT
        run_id,
        sum(extract(epoch FROM interval_end - interval_start))
            AS run_span_seconds
    FROM merged_run_intervals
    GROUP BY run_id
),
run_timing AS (
    SELECT
        r.run_id,
        r.project_id,
        r.run_name,
        coalesce(a.activity_count, 0) AS activity_count,
        coalesce(a.done_execution_count, 0) AS done_execution_count,
        coalesce(a.usable_execution_count, 0) AS usable_execution_count,
        coalesce(a.timing_provisional, false) AS timing_provisional,
        CASE
            WHEN coalesce(a.activity_count, 0) = 0 THEN 0.0
            WHEN coalesce(a.usable_execution_count, 0) = 0 THEN NULL
            ELSE coalesce(s.run_span_seconds, 0.0)
        END AS run_span_seconds,
        CASE
            WHEN coalesce(a.activity_count, 0) = 0 THEN 0.0
            WHEN coalesce(a.usable_execution_count, 0) = 0 THEN NULL
            ELSE coalesce(e.total_effort_seconds, 0.0)
        END AS total_effort_seconds
    FROM selected_runs r
    LEFT JOIN activity_facts a ON a.run_id = r.run_id
    LEFT JOIN run_effort e ON e.run_id = r.run_id
    LEFT JOIN run_span s ON s.run_id = r.run_id
),
validation_errors AS (
    SELECT
        d.run_id,
        min(d.execution_id) FILTER (
            WHERE d.revision_count = 0
        ) AS missing_revision_execution_id,
        min(d.category_id) FILTER (
            WHERE d.category_id IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM visible_categories vc
                  WHERE vc.category_id = d.category_id
              )
        ) AS invisible_category_id,
        min(d.execution_id) FILTER (
            WHERE d.latest_status_id IS NOT NULL
              AND (
                  st.id IS NULL
                  OR st.status_set_id <> d.status_set_id
              )
        ) AS invalid_status_execution_id,
        min(d.execution_id) FILTER (
            WHERE d.latest_environment IS NOT NULL
              AND jsonb_typeof(d.latest_environment) <> 'object'
        ) AS invalid_environment_execution_id
    FROM execution_data d
    LEFT JOIN statuses st ON st.id = d.latest_status_id
    GROUP BY d.run_id
)
"""

_CATEGORY_OUTPUT_CTES = """
, category_totals AS (
    SELECT
        d.run_id,
        d.category_id,
        d.category_name,
        d.suite_id,
        d.suite_name,
        count(*) AS all_execution_count,
        count(*) FILTER (
            WHERE a.execution_id IS NOT NULL
              AND d.latest_completed_at IS NOT NULL
        ) AS done_execution_count
    FROM execution_data d
    LEFT JOIN activity a
      ON a.run_id = d.run_id AND a.execution_id = d.execution_id
    GROUP BY d.run_id, d.category_id, d.category_name, d.suite_id, d.suite_name
),
category_status_counts AS (
    SELECT
        d.run_id,
        d.category_id,
        d.status_set_id,
        d.latest_status_id AS status_id,
        coalesce(st.name, 'unclassified') AS status_name,
        st.background_color,
        count(*) AS execution_count
    FROM execution_data d
    LEFT JOIN statuses st ON st.id = d.latest_status_id
    GROUP BY
        d.run_id, d.category_id, d.status_set_id, d.latest_status_id,
        st.name, st.background_color
),
category_status_set_json AS (
    SELECT
        run_id,
        category_id,
        status_set_id,
        jsonb_agg(
            jsonb_build_object(
                'status_id', status_id,
                'status_name', status_name,
                'execution_count', execution_count,
                'background_color', background_color
            )
            ORDER BY (status_id IS NULL), status_id
        ) AS statuses
    FROM category_status_counts
    GROUP BY run_id, category_id, status_set_id
),
category_json_rows AS (
    SELECT
        t.*,
        coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'status_set_id', s.status_set_id,
                    'statuses', s.statuses
                )
                ORDER BY s.status_set_id
            ),
            '[]'::jsonb
        ) AS status_sets
    FROM category_totals t
    LEFT JOIN category_status_set_json s
      ON s.run_id = t.run_id AND s.category_id = t.category_id
    GROUP BY
        t.run_id, t.category_id, t.category_name, t.suite_id, t.suite_name,
        t.all_execution_count, t.done_execution_count
),
category_output AS (
    SELECT
        run_id,
        jsonb_agg(
            jsonb_build_object(
                'category_id', category_id,
                'category_name', category_name,
                'test_suite_id', suite_id,
                'test_suite_name', suite_name,
                'done_execution_count', done_execution_count,
                'all_execution_count', all_execution_count,
                'status_sets', status_sets
            )
            ORDER BY category_id
        ) AS categories
    FROM category_json_rows
    GROUP BY run_id
)
"""

_ENVIRONMENT_OUTPUT_CTES = """
, environment_totals AS (
    SELECT
        d.run_id,
        d.environment_shape_id,
        d.latest_environment AS environment,
        count(*) AS all_execution_count,
        count(*) FILTER (
            WHERE a.execution_id IS NOT NULL
              AND d.latest_completed_at IS NOT NULL
        ) AS done_execution_count
    FROM execution_data d
    LEFT JOIN activity a
      ON a.run_id = d.run_id AND a.execution_id = d.execution_id
    GROUP BY d.run_id, d.environment_shape_id, d.latest_environment
),
environment_status_counts AS (
    SELECT
        d.run_id,
        d.environment_shape_id,
        d.latest_environment AS environment,
        d.status_set_id,
        d.latest_status_id AS status_id,
        coalesce(st.name, 'unclassified') AS status_name,
        st.background_color,
        count(*) AS execution_count
    FROM execution_data d
    LEFT JOIN statuses st ON st.id = d.latest_status_id
    GROUP BY
        d.run_id, d.environment_shape_id, d.latest_environment,
        d.status_set_id, d.latest_status_id, st.name, st.background_color
),
environment_status_set_json AS (
    SELECT
        run_id,
        environment_shape_id,
        environment,
        status_set_id,
        jsonb_agg(
            jsonb_build_object(
                'status_id', status_id,
                'status_name', status_name,
                'execution_count', execution_count,
                'background_color', background_color
            )
            ORDER BY (status_id IS NULL), status_id
        ) AS statuses
    FROM environment_status_counts
    GROUP BY run_id, environment_shape_id, environment, status_set_id
),
environment_json_rows AS (
    SELECT
        t.*,
        coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'status_set_id', s.status_set_id,
                    'statuses', s.statuses
                )
                ORDER BY s.status_set_id
            ),
            '[]'::jsonb
        ) AS status_sets
    FROM environment_totals t
    LEFT JOIN environment_status_set_json s
      ON s.run_id = t.run_id
     AND s.environment_shape_id IS NOT DISTINCT FROM t.environment_shape_id
     AND s.environment IS NOT DISTINCT FROM t.environment
    GROUP BY
        t.run_id, t.environment_shape_id, t.environment,
        t.all_execution_count, t.done_execution_count
),
environment_output AS (
    SELECT
        run_id,
        jsonb_agg(
            jsonb_build_object(
                'environment_shape_id', environment_shape_id,
                'environment', environment,
                'done_execution_count', done_execution_count,
                'all_execution_count', all_execution_count,
                'status_sets', status_sets
            )
            ORDER BY
                (environment_shape_id IS NOT NULL),
                environment_shape_id,
                coalesce(environment::text, 'null')
        ) AS environments
    FROM environment_json_rows
    GROUP BY run_id
)
"""

_PROJECT_USER_OUTPUT_CTES = """
, all_execution_counts AS (
    SELECT run_id, count(*) AS all_execution_count
    FROM execution_data
    GROUP BY run_id
),
user_activity AS (
    SELECT
        a.run_id,
        a.latest_assigned_to AS user_id,
        u.first_name,
        u.last_name,
        count(*) AS execution_count,
        count(*) FILTER (
            WHERE a.latest_completed_at IS NOT NULL
        ) AS done_execution_count,
        count(*) FILTER (WHERE a.timing_usable) AS usable_execution_count,
        bool_or(
            a.timing_usable
            AND a.latest_running
            AND a.run_done_at IS NULL
        ) AS timing_provisional
    FROM activity a
    JOIN users u ON u.id = a.latest_assigned_to
    WHERE a.latest_assigned_to IS NOT NULL
    GROUP BY a.run_id, a.latest_assigned_to, u.first_name, u.last_name
),
user_effort AS (
    SELECT
        run_id,
        assigned_to AS user_id,
        sum(extract(epoch FROM interval_end - interval_start))
            AS total_effort_seconds
    FROM activity_intervals
    WHERE assigned_to IS NOT NULL
    GROUP BY run_id, assigned_to
),
ordered_user_intervals AS (
    SELECT
        i.*,
        max(interval_end) OVER (
            PARTITION BY run_id, assigned_to
            ORDER BY interval_start, interval_end
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS previous_interval_end
    FROM activity_intervals i
    WHERE assigned_to IS NOT NULL
),
user_interval_islands AS (
    SELECT
        i.*,
        sum(
            CASE
                WHEN previous_interval_end IS NULL
                  OR interval_start > previous_interval_end
                THEN 1 ELSE 0
            END
        ) OVER (
            PARTITION BY run_id, assigned_to
            ORDER BY interval_start, interval_end
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS island_id
    FROM ordered_user_intervals i
),
merged_user_intervals AS (
    SELECT
        run_id,
        assigned_to AS user_id,
        island_id,
        min(interval_start) AS interval_start,
        max(interval_end) AS interval_end
    FROM user_interval_islands
    GROUP BY run_id, assigned_to, island_id
),
user_span AS (
    SELECT
        run_id,
        user_id,
        sum(extract(epoch FROM interval_end - interval_start))
            AS work_span_seconds
    FROM merged_user_intervals
    GROUP BY run_id, user_id
),
user_metrics AS (
    SELECT
        a.*,
        CASE
            WHEN a.usable_execution_count = 0 THEN NULL
            ELSE coalesce(s.work_span_seconds, 0.0)
        END AS work_span_seconds,
        CASE
            WHEN a.usable_execution_count = 0 THEN NULL
            ELSE coalesce(e.total_effort_seconds, 0.0)
        END AS total_effort_seconds,
        CASE
            WHEN a.usable_execution_count = a.execution_count THEN 'complete'
            WHEN a.usable_execution_count = 0 THEN 'unavailable'
            ELSE 'partial'
        END AS coverage_state
    FROM user_activity a
    LEFT JOIN user_effort e
      ON e.run_id = a.run_id AND e.user_id = a.user_id
    LEFT JOIN user_span s
      ON s.run_id = a.run_id AND s.user_id = a.user_id
),
users_output AS (
    SELECT
        run_id,
        jsonb_agg(
            jsonb_build_object(
                'user_id', user_id,
                'user_name', trim(concat(first_name, ' ', last_name)),
                'done_execution_count', done_execution_count,
                'work_span_seconds', work_span_seconds,
                'total_effort_seconds', total_effort_seconds,
                'timing_provisional', coalesce(timing_provisional, false),
                'timing_coverage', jsonb_build_object(
                    'execution_count', execution_count,
                    'usable_execution_count', usable_execution_count,
                    'complete', usable_execution_count = execution_count,
                    'coverage_state', coverage_state
                )
            )
            ORDER BY user_id
        ) AS users
    FROM user_metrics
    GROUP BY run_id
)
"""


class ExecutionAnalyticsService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def run_categories(
        self,
        run_id: int,
        user_id: int,
        completed_from: date | None = None,
        completed_to: date | None = None,
    ) -> list[RunCategoryAggregateResponse]:
        params = self._run_params(
            user_id,
            run_id=run_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        statement = _RUN_ANALYTICS_CTES + _CATEGORY_OUTPUT_CTES + """
SELECT
    t.*,
    coalesce(c.categories, '[]'::jsonb) AS categories,
    v.missing_revision_execution_id,
    v.invisible_category_id,
    v.invalid_status_execution_id
FROM run_timing t
LEFT JOIN category_output c ON c.run_id = t.run_id
LEFT JOIN validation_errors v ON v.run_id = t.run_id
ORDER BY t.run_id
"""
        rows = self.db.execute(self._statement(statement), params).mappings().all()
        if not rows:
            raise ProjectPermissionDenied("Run does not exist or is not accessible.")
        row = rows[0]
        self._validate_run(row)
        return [
            RunCategoryAggregateResponse(
                run_id=row["run_id"],
                run_name=row["run_name"],
                run_span_seconds=row["run_span_seconds"],
                total_effort_seconds=row["total_effort_seconds"],
                timing_provisional=row["timing_provisional"],
                timing_coverage=self._coverage(
                    row["activity_count"],
                    row["usable_execution_count"],
                ),
                categories=[
                    CategoryExecutionAggregateResponse(
                        category_id=category["category_id"],
                        category_name=category["category_name"],
                        test_suite_id=category["test_suite_id"],
                        test_suite_name=category["test_suite_name"],
                        done_execution_count=category["done_execution_count"],
                        all_execution_count=category["all_execution_count"],
                        status_sets=self._status_sets(category["status_sets"]),
                    )
                    for category in row["categories"]
                ],
            )
        ]

    def run_environments(
        self,
        run_id: int,
        user_id: int,
        completed_from: date | None = None,
        completed_to: date | None = None,
    ) -> list[RunEnvironmentAggregateResponse]:
        params = self._run_params(
            user_id,
            run_id=run_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        statement = _RUN_ANALYTICS_CTES + _ENVIRONMENT_OUTPUT_CTES + """
SELECT
    t.*,
    coalesce(e.environments, '[]'::jsonb) AS environments,
    v.missing_revision_execution_id,
    v.invisible_category_id,
    v.invalid_status_execution_id,
    v.invalid_environment_execution_id
FROM run_timing t
LEFT JOIN environment_output e ON e.run_id = t.run_id
LEFT JOIN validation_errors v ON v.run_id = t.run_id
ORDER BY t.run_id
"""
        rows = self.db.execute(self._statement(statement), params).mappings().all()
        if not rows:
            raise ProjectPermissionDenied("Run does not exist or is not accessible.")
        row = rows[0]
        self._validate_run(row, validate_environment=True)
        return [
            RunEnvironmentAggregateResponse(
                run_id=row["run_id"],
                run_name=row["run_name"],
                run_span_seconds=row["run_span_seconds"],
                total_effort_seconds=row["total_effort_seconds"],
                timing_provisional=row["timing_provisional"],
                timing_coverage=self._coverage(
                    row["activity_count"],
                    row["usable_execution_count"],
                ),
                environments=[
                    EnvironmentExecutionAggregateResponse(
                        environment_shape_id=environment["environment_shape_id"],
                        environment=environment["environment"],
                        done_execution_count=environment["done_execution_count"],
                        all_execution_count=environment["all_execution_count"],
                        status_sets=self._status_sets(
                            environment["status_sets"]
                        ),
                    )
                    for environment in row["environments"]
                ],
            )
        ]

    def project_runs_by_user(
        self,
        project_id: int,
        user_id: int,
        completed_from: date | None = None,
        completed_to: date | None = None,
    ) -> list[ProjectRunUserAggregateResponse]:
        self.project_permission_queries.require_projects(
            {project_id},
            user_id,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        params = self._run_params(
            user_id,
            project_id=project_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        statement = _RUN_ANALYTICS_CTES + _PROJECT_USER_OUTPUT_CTES + """
SELECT
    t.*,
    coalesce(c.all_execution_count, 0) AS all_execution_count,
    coalesce(u.users, '[]'::jsonb) AS users,
    v.missing_revision_execution_id
FROM run_timing t
LEFT JOIN all_execution_counts c ON c.run_id = t.run_id
LEFT JOIN users_output u ON u.run_id = t.run_id
LEFT JOIN validation_errors v ON v.run_id = t.run_id
ORDER BY t.run_id
"""
        rows = self.db.execute(self._statement(statement), params).mappings().all()
        responses = []
        for row in rows:
            if row["missing_revision_execution_id"] is not None:
                raise RuntimeError(
                    "Execution "
                    f"{row['missing_revision_execution_id']} has no initial revision."
                )
            responses.append(
                ProjectRunUserAggregateResponse(
                    project_id=row["project_id"],
                    run_id=row["run_id"],
                    run_name=row["run_name"],
                    done_execution_count=row["done_execution_count"],
                    all_execution_count=row["all_execution_count"],
                    run_span_seconds=row["run_span_seconds"],
                    total_effort_seconds=row["total_effort_seconds"],
                    timing_provisional=row["timing_provisional"],
                    timing_coverage=self._coverage(
                        row["activity_count"],
                        row["usable_execution_count"],
                    ),
                    users=[
                        UserRunExecutionAggregateResponse(**user)
                        for user in row["users"]
                    ],
                )
            )
        return responses

    def _run_params(
        self,
        user_id: int,
        *,
        run_id: int | None = None,
        project_id: int | None = None,
        completed_from: date | None,
        completed_to: date | None,
    ) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "project_permission_code": (
                ProjectPermission.TEST_EXECUTION_READ_SCOPED.code
            ),
            "catalog_permission_code": (
                ProjectPermission.TEST_CATALOG_READ_SCOPED.code
            ),
            "project_id": project_id,
            "run_id": run_id,
            "completed_from": completed_from,
            "completed_to": completed_to,
            "query_time": datetime.now(timezone.utc),
        }

    @staticmethod
    def _statement(statement: str) -> TextClause:
        return text(statement)

    def _validate_run(
        self,
        row: Mapping[str, Any],
        *,
        validate_environment: bool = False,
    ) -> None:
        if row["invisible_category_id"] is not None:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )
        if row["missing_revision_execution_id"] is not None:
            raise RuntimeError(
                "Execution "
                f"{row['missing_revision_execution_id']} has no initial revision."
            )
        if row["invalid_status_execution_id"] is not None:
            raise RuntimeError(
                "Execution revision status does not belong to its "
                "test-case version status set "
                f"(execution {row['invalid_status_execution_id']})."
            )
        if (
            validate_environment
            and row["invalid_environment_execution_id"] is not None
        ):
            raise RuntimeError(
                "Execution "
                f"{row['invalid_environment_execution_id']} has an invalid environment."
            )

    @staticmethod
    def _coverage(
        execution_count: int,
        usable_execution_count: int,
    ) -> ExecutionTimingCoverageResponse:
        if usable_execution_count == execution_count:
            coverage_state = "complete"
        elif usable_execution_count == 0:
            coverage_state = "unavailable"
        else:
            coverage_state = "partial"
        return ExecutionTimingCoverageResponse(
            execution_count=execution_count,
            usable_execution_count=usable_execution_count,
            complete=execution_count == usable_execution_count,
            coverage_state=coverage_state,
        )

    @staticmethod
    def _status_sets(
        values: list[dict[str, Any]],
    ) -> list[ExecutionStatusSetCountResponse]:
        return [
            ExecutionStatusSetCountResponse(
                status_set_id=status_set["status_set_id"],
                statuses=[
                    ExecutionStatusCountResponse(**status)
                    for status in status_set["statuses"]
                ],
            )
            for status_set in values
        ]
