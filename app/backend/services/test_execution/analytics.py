import json
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Date, and_, case, cast, func, not_, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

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
)
from app.database.model.identity.users import Users
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_permissions import ProjectPermissions
from app.database.model.projects.project_role_permissions import (
    ProjectRolePermissions,
)
from app.database.model.projects.project_roles import ProjectRoles
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.statuses import Statuses
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites
from app.database.model.test_execution.executions import Executions
from app.database.model.test_execution.execution_revisions import (
    ExecutionRevisions,
)
from app.database.model.test_execution.runs import Runs


class ExecutionAnalyticsService:
    def __init__(self, db: Session):
        self.db = db

    def run_categories(
        self,
        run_id: int,
        user_id: int,
        completed_from: date | None = None,
        completed_to: date | None = None,
    ) -> list[RunCategoryAggregateResponse]:
        queries = self._queries(
            user_id,
            run_id=run_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        summary = self._load_run_summary(queries)
        row = summary[0]
        self._validate_run(row, check_environment=False)

        grouped_rows = self.db.execute(
            self._category_aggregation_query(queries)
        ).mappings()
        categories: dict[int, dict[str, Any]] = {}
        for result in grouped_rows:
            category = categories.setdefault(
                result["category_id"],
                {
                    "category_id": result["category_id"],
                    "category_name": result["category_name"],
                    "test_suite_id": result["suite_id"],
                    "test_suite_name": result["suite_name"],
                    "done_execution_count": 0,
                    "all_execution_count": 0,
                    "status_sets": defaultdict(list),
                },
            )
            category["done_execution_count"] += result["done_count"]
            category["all_execution_count"] += result["execution_count"]
            category["status_sets"][result["status_set_id"]].append(
                self._status_count(result)
            )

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
                    for _, category in sorted(categories.items())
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
        queries = self._queries(
            user_id,
            run_id=run_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        summary = self._load_run_summary(queries)
        row = summary[0]
        self._validate_run(row, check_environment=True)

        grouped_rows = self.db.execute(
            self._environment_aggregation_query(queries)
        ).mappings()
        environments: dict[tuple[int | None, str], dict[str, Any]] = {}
        for result in grouped_rows:
            environment_key = json.dumps(
                result["environment"],
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
            key = (result["environment_shape_id"], environment_key)
            environment = environments.setdefault(
                key,
                {
                    "environment_shape_id": result["environment_shape_id"],
                    "environment": result["environment"],
                    "done_execution_count": 0,
                    "all_execution_count": 0,
                    "status_sets": defaultdict(list),
                },
            )
            environment["done_execution_count"] += result["done_count"]
            environment["all_execution_count"] += result["execution_count"]
            environment["status_sets"][result["status_set_id"]].append(
                self._status_count(result)
            )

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
                        status_sets=self._status_sets(environment["status_sets"]),
                    )
                    for _, environment in sorted(
                        environments.items(),
                        key=lambda item: (
                            item[0][0] is not None,
                            item[0][0] or 0,
                            item[0][1],
                        ),
                    )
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
        self._require_project_permission(
            project_id,
            user_id,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        queries = self._queries(
            user_id,
            project_id=project_id,
            completed_from=completed_from,
            completed_to=completed_to,
        )
        summaries = self._load_run_summary(queries)
        counts = self.db.execute(
            self._run_execution_counts_query(queries)
        ).mappings()
        execution_counts = {
            result["run_id"]: result["all_execution_count"]
            for result in counts
        }
        user_rows = self.db.execute(self._user_aggregation_query(queries)).mappings()
        users_by_run: dict[int, list[UserRunExecutionAggregateResponse]] = (
            defaultdict(list)
        )
        for result in user_rows:
            users_by_run[result["run_id"]].append(
                UserRunExecutionAggregateResponse(
                    user_id=result["user_id"],
                    user_name=f"{result['first_name']} {result['last_name']}".strip(),
                    done_execution_count=result["done_execution_count"],
                    work_span_seconds=result["work_span_seconds"],
                    total_effort_seconds=result["total_effort_seconds"],
                    timing_provisional=result["timing_provisional"],
                    timing_coverage=self._coverage(
                        result["execution_count"],
                        result["usable_execution_count"],
                    ),
                )
            )

        responses = []
        for row in summaries:
            self._validate_run(
                row,
                check_environment=False,
                check_visibility=False,
                check_status=False,
            )
            responses.append(
                ProjectRunUserAggregateResponse(
                    project_id=row["project_id"],
                    run_id=row["run_id"],
                    run_name=row["run_name"],
                    done_execution_count=row["done_execution_count"],
                    all_execution_count=execution_counts.get(row["run_id"], 0),
                    run_span_seconds=row["run_span_seconds"],
                    total_effort_seconds=row["total_effort_seconds"],
                    timing_provisional=row["timing_provisional"],
                    timing_coverage=self._coverage(
                        row["activity_count"],
                        row["usable_execution_count"],
                    ),
                    users=users_by_run[row["run_id"]],
                )
            )
        return responses

    def _queries(
        self,
        user_id: int,
        *,
        run_id: int | None = None,
        project_id: int | None = None,
        completed_from: date | None,
        completed_to: date | None,
    ) -> dict[str, Any]:
        run_permission_projects = self._projects_with_permission(
            user_id,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        ).cte("readable_projects")
        catalog_permission_projects = self._projects_with_permission(
            user_id,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
        ).cte("readable_catalog_projects")
        visible_categories = (
            select(Categories.id.label("category_id"))
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .where(
                TestSuites.active.is_(True),
                or_(
                    TestSuites.project_id.is_(None),
                    TestSuites.project_id.in_(
                        select(catalog_permission_projects.c.project_id)
                    ),
                ),
            )
            .cte("visible_categories")
        )

        run_conditions = [
            Runs.project_id.in_(
                select(run_permission_projects.c.project_id)
            )
        ]
        if project_id is not None:
            run_conditions.append(Runs.project_id == project_id)
        if run_id is not None:
            run_conditions.append(Runs.id == run_id)
        selected_runs = (
            select(
                Runs.id.label("run_id"),
                Runs.project_id,
                Runs.name.label("run_name"),
                Runs.started_at,
                Runs.done_at,
            )
            .where(*run_conditions)
            .cte("selected_runs")
        )
        run_executions = (
            select(
                selected_runs.c.run_id,
                selected_runs.c.project_id,
                selected_runs.c.run_name,
                selected_runs.c.started_at.label("run_started_at"),
                selected_runs.c.done_at.label("run_done_at"),
                Executions.id.label("execution_id"),
                TestCaseVersions.status_set_id,
                TestCaseVersions.environment_shape_id,
                Categories.id.label("category_id"),
                Categories.name.label("category_name"),
                TestSuites.id.label("suite_id"),
                TestSuites.name.label("suite_name"),
            )
            .select_from(selected_runs)
            .outerjoin(Executions, Executions.run_id == selected_runs.c.run_id)
            .outerjoin(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .outerjoin(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .outerjoin(Categories, Categories.id == TestCases.category_id)
            .outerjoin(TestSuites, TestSuites.id == Categories.test_suite_id)
            .cte("run_executions")
        )
        revision_order = ExecutionRevisions.revision_number
        revision_rows = (
            select(
                run_executions,
                ExecutionRevisions.revision_number,
                ExecutionRevisions.action,
                ExecutionRevisions.created_at.label("revision_created_at"),
                ExecutionRevisions.running,
                ExecutionRevisions.started_at,
                ExecutionRevisions.completed_at,
                ExecutionRevisions.status_id,
                ExecutionRevisions.assigned_to,
                ExecutionRevisions.environment,
                func.lag(ExecutionRevisions.running)
                .over(
                    partition_by=(
                        run_executions.c.run_id,
                        run_executions.c.execution_id,
                    ),
                    order_by=revision_order,
                )
                .label("previous_running"),
                func.max(
                    case((ExecutionRevisions.started_at.is_not(None), 1), else_=0)
                )
                .over(
                    partition_by=(
                        run_executions.c.run_id,
                        run_executions.c.execution_id,
                    ),
                    order_by=revision_order,
                    rows=(None, -1),
                )
                .label("started_before"),
                func.row_number()
                .over(
                    partition_by=(
                        run_executions.c.run_id,
                        run_executions.c.execution_id,
                    ),
                    order_by=revision_order.desc(),
                )
                .label("latest_rank"),
            )
            .select_from(run_executions)
            .outerjoin(
                ExecutionRevisions,
                ExecutionRevisions.execution_id
                == run_executions.c.execution_id,
            )
            .cte("revision_rows")
        )
        starts_interval = and_(
            revision_rows.c.revision_number.is_not(None),
            revision_rows.c.running.is_(True),
            not_(func.coalesce(revision_rows.c.previous_running, False)),
        )
        ends_interval = and_(
            revision_rows.c.revision_number.is_not(None),
            func.coalesce(revision_rows.c.previous_running, False),
            revision_rows.c.running.is_(False),
        )
        transition_rows = (
            select(
                revision_rows,
                case((starts_interval, 1), else_=0).label(
                    "starts_active_interval"
                ),
                case((ends_interval, 1), else_=0).label(
                    "ends_active_interval"
                ),
                case(
                    (
                        starts_interval,
                        case(
                            (
                                func.coalesce(
                                    revision_rows.c.started_before,
                                    0,
                                )
                                == 0,
                                revision_rows.c.started_at,
                            ),
                            else_=revision_rows.c.revision_created_at,
                        ),
                    ),
                    else_=None,
                ).label("active_interval_start"),
                case(
                    (
                        ends_interval,
                        case(
                            (
                                and_(
                                    revision_rows.c.action == "completed",
                                    revision_rows.c.completed_at.is_not(None),
                                ),
                                revision_rows.c.completed_at,
                            ),
                            else_=revision_rows.c.revision_created_at,
                        ),
                    ),
                    else_=None,
                ).label("active_interval_end"),
                func.sum(case((starts_interval, 1), else_=0))
                .over(
                    partition_by=(
                        revision_rows.c.run_id,
                        revision_rows.c.execution_id,
                    ),
                    order_by=revision_rows.c.revision_number,
                    rows=(None, 0),
                )
                .label("active_interval_group"),
            )
            .cte("transition_rows")
        )
        revision_facts = (
            select(
                transition_rows.c.run_id,
                transition_rows.c.execution_id,
                func.count(transition_rows.c.revision_number).label(
                    "revision_count"
                ),
                func.bool_or(
                    or_(
                        transition_rows.c.started_at.is_not(None),
                        transition_rows.c.running.is_(True),
                    )
                ).label("has_started_or_running"),
                func.bool_or(
                    and_(
                        transition_rows.c.starts_active_interval == 1,
                        transition_rows.c.active_interval_start.is_(None),
                    )
                ).label("has_invalid_interval_start"),
                func.bool_or(
                    and_(
                        transition_rows.c.revision_number == 1,
                        transition_rows.c.action == "legacy_snapshot",
                        transition_rows.c.started_at.is_not(None),
                    )
                ).label("has_legacy_started_snapshot"),
                func.bool_or(
                    and_(
                        transition_rows.c.latest_rank == 1,
                        transition_rows.c.running.is_(True),
                    )
                ).label("latest_running"),
            )
            .where(transition_rows.c.execution_id.is_not(None))
            .group_by(
                transition_rows.c.run_id,
                transition_rows.c.execution_id,
            )
            .cte("revision_facts")
        )
        latest_revisions = (
            select(revision_rows)
            .where(
                revision_rows.c.latest_rank == 1,
                revision_rows.c.revision_number.is_not(None),
            )
            .cte("latest_revisions")
        )
        has_started_or_running = func.coalesce(
            revision_facts.c.has_started_or_running,
            False,
        )
        timing_usable = case(
            (func.coalesce(revision_facts.c.revision_count, 0) == 0, False),
            (
                run_executions.c.run_started_at.is_(None),
                not_(has_started_or_running),
            ),
            else_=and_(
                not_(
                    func.coalesce(
                        revision_facts.c.has_invalid_interval_start,
                        False,
                    )
                ),
                not_(
                    func.coalesce(
                        revision_facts.c.has_legacy_started_snapshot,
                        False,
                    )
                ),
            ),
        )
        execution_data = (
            select(
                run_executions,
                func.coalesce(revision_facts.c.revision_count, 0).label(
                    "revision_count"
                ),
                func.coalesce(revision_facts.c.latest_running, False).label(
                    "latest_running"
                ),
                latest_revisions.c.action.label("latest_action"),
                latest_revisions.c.completed_at.label("latest_completed_at"),
                latest_revisions.c.status_id.label("latest_status_id"),
                latest_revisions.c.assigned_to.label("latest_assigned_to"),
                case(
                    (
                        func.jsonb_typeof(
                            latest_revisions.c.environment
                        )
                        == "null",
                        None,
                    ),
                    else_=latest_revisions.c.environment,
                ).label("latest_environment"),
                timing_usable.label("timing_usable"),
            )
            .select_from(run_executions)
            .outerjoin(
                revision_facts,
                and_(
                    revision_facts.c.run_id == run_executions.c.run_id,
                    revision_facts.c.execution_id
                    == run_executions.c.execution_id,
                ),
            )
            .outerjoin(
                latest_revisions,
                and_(
                    latest_revisions.c.run_id == run_executions.c.run_id,
                    latest_revisions.c.execution_id
                    == run_executions.c.execution_id,
                ),
            )
            .where(run_executions.c.execution_id.is_not(None))
            .cte("execution_data")
        )

        completion_predicates = []
        if completed_from is not None:
            completion_predicates.append(
                cast(
                    func.timezone(
                        "UTC",
                        execution_data.c.latest_completed_at,
                    ),
                    Date,
                )
                >= completed_from
            )
        if completed_to is not None:
            completion_predicates.append(
                cast(
                    func.timezone(
                        "UTC",
                        execution_data.c.latest_completed_at,
                    ),
                    Date,
                )
                <= completed_to
            )
        activity_predicate = execution_data.c.latest_completed_at.is_not(None)
        if completion_predicates:
            activity_predicate = and_(
                activity_predicate,
                *completion_predicates,
            )
        else:
            activity_predicate = True
        activity = (
            select(execution_data)
            .where(activity_predicate)
            .cte("activity")
        )
        interval_groups = (
            select(
                transition_rows.c.run_id,
                transition_rows.c.execution_id,
                transition_rows.c.active_interval_group,
                func.min(transition_rows.c.active_interval_start)
                .filter(transition_rows.c.starts_active_interval == 1)
                .label("interval_start"),
                func.max(transition_rows.c.active_interval_end)
                .filter(transition_rows.c.ends_active_interval == 1)
                .label("interval_end"),
            )
            .where(
                transition_rows.c.execution_id.is_not(None),
                transition_rows.c.active_interval_group > 0,
            )
            .group_by(
                transition_rows.c.run_id,
                transition_rows.c.execution_id,
                transition_rows.c.active_interval_group,
            )
            .cte("interval_groups")
        )
        query_time = datetime.now(timezone.utc)
        interval_end = func.least(
            func.coalesce(
                interval_groups.c.interval_end,
                func.coalesce(
                    run_executions.c.run_done_at,
                    query_time,
                ),
            ),
            func.coalesce(run_executions.c.run_done_at, query_time),
        )
        interval_start = func.greatest(
            interval_groups.c.interval_start,
            run_executions.c.run_started_at,
        )
        clipped_intervals = (
            select(
                run_executions.c.run_id,
                run_executions.c.execution_id,
                latest_revisions.c.assigned_to.label("assigned_to"),
                interval_start.label("interval_start"),
                interval_end.label("interval_end"),
            )
            .select_from(interval_groups)
            .join(
                execution_data,
                and_(
                    execution_data.c.run_id == interval_groups.c.run_id,
                    execution_data.c.execution_id
                    == interval_groups.c.execution_id,
                ),
            )
            .join(
                run_executions,
                and_(
                    run_executions.c.run_id == interval_groups.c.run_id,
                    run_executions.c.execution_id
                    == interval_groups.c.execution_id,
                ),
            )
            .join(
                latest_revisions,
                and_(
                    latest_revisions.c.run_id == interval_groups.c.run_id,
                    latest_revisions.c.execution_id
                    == interval_groups.c.execution_id,
                ),
            )
            .where(
                execution_data.c.timing_usable.is_(True),
                run_executions.c.run_started_at.is_not(None),
                interval_groups.c.interval_start.is_not(None),
                interval_end > interval_start,
            )
            .cte("clipped_intervals")
        )
        activity_intervals = (
            select(clipped_intervals)
            .join(
                activity,
                and_(
                    activity.c.run_id == clipped_intervals.c.run_id,
                    activity.c.execution_id
                    == clipped_intervals.c.execution_id,
                ),
            )
            .cte("activity_intervals")
        )
        activity_facts = (
            select(
                activity.c.run_id,
                func.count().label("activity_count"),
                func.count()
                .filter(activity.c.latest_completed_at.is_not(None))
                .label("done_execution_count"),
                func.count()
                .filter(activity.c.timing_usable.is_(True))
                .label("usable_execution_count"),
                func.bool_or(
                    and_(
                        activity.c.timing_usable.is_(True),
                        activity.c.latest_running.is_(True),
                        activity.c.run_done_at.is_(None),
                    )
                ).label("timing_provisional"),
            )
            .group_by(activity.c.run_id)
            .cte("activity_facts")
        )
        run_effort = (
            select(
                activity_intervals.c.run_id,
                func.sum(
                    func.extract(
                        "epoch",
                        activity_intervals.c.interval_end
                        - activity_intervals.c.interval_start,
                    )
                ).label("total_effort_seconds"),
            )
            .group_by(activity_intervals.c.run_id)
            .cte("run_effort")
        )
        ordered_run_intervals = (
            select(
                activity_intervals,
                func.max(activity_intervals.c.interval_end)
                .over(
                    partition_by=activity_intervals.c.run_id,
                    order_by=(
                        activity_intervals.c.interval_start,
                        activity_intervals.c.interval_end,
                    ),
                    rows=(None, -1),
                )
                .label("previous_interval_end"),
            )
            .cte("ordered_run_intervals")
        )
        run_interval_islands = (
            select(
                ordered_run_intervals,
                func.sum(
                    case(
                        (
                            or_(
                                ordered_run_intervals.c.previous_interval_end.is_(
                                    None
                                ),
                                ordered_run_intervals.c.interval_start
                                > ordered_run_intervals.c.previous_interval_end,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                )
                .over(
                    partition_by=ordered_run_intervals.c.run_id,
                    order_by=(
                        ordered_run_intervals.c.interval_start,
                        ordered_run_intervals.c.interval_end,
                    ),
                    rows=(None, 0),
                )
                .label("island_id"),
            )
            .cte("run_interval_islands")
        )
        merged_run_intervals = (
            select(
                run_interval_islands.c.run_id,
                run_interval_islands.c.island_id,
                func.min(run_interval_islands.c.interval_start).label(
                    "interval_start"
                ),
                func.max(run_interval_islands.c.interval_end).label(
                    "interval_end"
                ),
            )
            .group_by(
                run_interval_islands.c.run_id,
                run_interval_islands.c.island_id,
            )
            .cte("merged_run_intervals")
        )
        run_span = (
            select(
                merged_run_intervals.c.run_id,
                func.sum(
                    func.extract(
                        "epoch",
                        merged_run_intervals.c.interval_end
                        - merged_run_intervals.c.interval_start,
                    )
                ).label("run_span_seconds"),
            )
            .group_by(merged_run_intervals.c.run_id)
            .cte("run_span")
        )
        run_timing = (
            select(
                selected_runs.c.run_id,
                selected_runs.c.project_id,
                selected_runs.c.run_name,
                func.coalesce(activity_facts.c.activity_count, 0).label(
                    "activity_count"
                ),
                func.coalesce(
                    activity_facts.c.done_execution_count,
                    0,
                ).label("done_execution_count"),
                func.coalesce(
                    activity_facts.c.usable_execution_count,
                    0,
                ).label("usable_execution_count"),
                func.coalesce(
                    activity_facts.c.timing_provisional,
                    False,
                ).label("timing_provisional"),
                case(
                    (func.coalesce(activity_facts.c.activity_count, 0) == 0, 0.0),
                    (
                        func.coalesce(
                            activity_facts.c.usable_execution_count,
                            0,
                        )
                        == 0,
                        None,
                    ),
                    else_=func.coalesce(run_span.c.run_span_seconds, 0.0),
                ).label("run_span_seconds"),
                case(
                    (func.coalesce(activity_facts.c.activity_count, 0) == 0, 0.0),
                    (
                        func.coalesce(
                            activity_facts.c.usable_execution_count,
                            0,
                        )
                        == 0,
                        None,
                    ),
                    else_=func.coalesce(
                        run_effort.c.total_effort_seconds,
                        0.0,
                    ),
                ).label("total_effort_seconds"),
            )
            .select_from(selected_runs)
            .outerjoin(
                activity_facts,
                activity_facts.c.run_id == selected_runs.c.run_id,
            )
            .outerjoin(
                run_effort,
                run_effort.c.run_id == selected_runs.c.run_id,
            )
            .outerjoin(run_span, run_span.c.run_id == selected_runs.c.run_id)
            .cte("run_timing")
        )

        missing_revision = func.min(
            case(
                (
                    execution_data.c.revision_count == 0,
                    execution_data.c.execution_id,
                ),
                else_=None,
            )
        ).label("missing_revision_execution_id")
        invisible_category = func.min(
            case(
                (
                    and_(
                        execution_data.c.category_id.is_not(None),
                        not_(
                            select(visible_categories.c.category_id)
                            .where(
                                visible_categories.c.category_id
                                == execution_data.c.category_id
                            )
                            .exists()
                        ),
                    ),
                    execution_data.c.category_id,
                ),
                else_=None,
            )
        ).label("invisible_category_id")
        status_alias = Statuses.__table__.alias("analytics_status")
        invalid_status = func.min(
            case(
                (
                    and_(
                        execution_data.c.latest_status_id.is_not(None),
                        or_(
                            status_alias.c.id.is_(None),
                            status_alias.c.status_set_id
                            != execution_data.c.status_set_id,
                        ),
                    ),
                    execution_data.c.execution_id,
                ),
                else_=None,
            )
        ).label("invalid_status_execution_id")
        invalid_environment = func.min(
            case(
                (
                    and_(
                        execution_data.c.latest_environment.is_not(None),
                        func.jsonb_typeof(
                            execution_data.c.latest_environment
                        )
                        != "object",
                    ),
                    execution_data.c.execution_id,
                ),
                else_=None,
            )
        ).label("invalid_environment_execution_id")
        validation_errors = (
            select(
                execution_data.c.run_id,
                missing_revision,
                invisible_category,
                invalid_status,
                invalid_environment,
            )
            .select_from(execution_data)
            .outerjoin(
                status_alias,
                status_alias.c.id == execution_data.c.latest_status_id,
            )
            .group_by(execution_data.c.run_id)
            .cte("validation_errors")
        )

        return {
            "activity": activity,
            "activity_facts": activity_facts,
            "activity_intervals": activity_intervals,
            "clipped_intervals": clipped_intervals,
            "execution_data": execution_data,
            "interval_groups": interval_groups,
            "merged_run_intervals": merged_run_intervals,
            "run_executions": run_executions,
            "run_effort": run_effort,
            "run_interval_islands": run_interval_islands,
            "run_span": run_span,
            "run_timing": run_timing,
            "requested_run_id": run_id,
            "selected_runs": selected_runs,
            "transition_rows": transition_rows,
            "validation_errors": validation_errors,
            "visible_categories": visible_categories,
        }

    def _projects_with_permission(
        self,
        user_id: int,
        permission: ProjectPermission,
    ):
        return (
            select(ProjectMembers.project_id)
            .join(ProjectRoles, ProjectRoles.id == ProjectMembers.role_id)
            .join(
                ProjectRolePermissions,
                ProjectRolePermissions.role_id == ProjectRoles.id,
            )
            .join(
                ProjectPermissions,
                ProjectPermissions.id == ProjectRolePermissions.permission_id,
            )
            .where(
                ProjectMembers.user_id == user_id,
                ProjectPermissions.code == permission.code,
            )
            .distinct()
        )

    def _require_project_permission(
        self,
        project_id: int,
        user_id: int,
        permission: ProjectPermission,
    ) -> None:
        allowed_project_id = self.db.execute(
            self._projects_with_permission(user_id, permission).where(
                ProjectMembers.project_id == project_id
            )
        ).scalar()
        if allowed_project_id is None:
            raise ProjectPermissionDenied(
                "User does not have the required project permission for "
                f"projects: [{project_id}]"
            )

    def _load_run_summary(
        self,
        queries: dict[str, Any],
    ) -> list[dict[str, Any]]:
        run_timing = queries["run_timing"]
        validation_errors = queries["validation_errors"]
        statement = (
            select(
                run_timing,
                validation_errors.c.missing_revision_execution_id,
                validation_errors.c.invisible_category_id,
                validation_errors.c.invalid_status_execution_id,
                validation_errors.c.invalid_environment_execution_id,
            )
            .select_from(run_timing)
            .outerjoin(
                validation_errors,
                validation_errors.c.run_id == run_timing.c.run_id,
            )
            .order_by(run_timing.c.run_id)
        )
        rows = self.db.execute(statement).mappings().all()
        if not rows and queries["requested_run_id"] is not None:
            # A requested run outside the caller's project scope is not disclosed.
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )
        return rows

    @staticmethod
    def _validate_run(
        row: dict[str, Any],
        *,
        check_environment: bool,
        check_visibility: bool = True,
        check_status: bool = True,
    ) -> None:
        if check_visibility and row["invisible_category_id"] is not None:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )
        if row["missing_revision_execution_id"] is not None:
            raise RuntimeError(
                "Execution "
                f"{row['missing_revision_execution_id']} has no initial revision."
            )
        if (
            check_status
            and row["invalid_status_execution_id"] is not None
        ):
            raise RuntimeError(
                "Execution revision status does not belong to its "
                "test-case version status set "
                f"(execution {row['invalid_status_execution_id']})."
            )
        if (
            check_environment
            and row["invalid_environment_execution_id"] is not None
        ):
            raise RuntimeError(
                "Execution "
                f"{row['invalid_environment_execution_id']} has an invalid environment."
            )

    @staticmethod
    def _category_aggregation_query(queries: dict[str, Any]) -> Select:
        execution_data = queries["execution_data"]
        activity = queries["activity"]
        done_count = func.sum(
            case(
                (
                    and_(
                        activity.c.execution_id.is_not(None),
                        execution_data.c.latest_completed_at.is_not(None),
                    ),
                    1,
                ),
                else_=0,
            )
        )
        return (
            select(
                execution_data.c.category_id,
                execution_data.c.category_name,
                execution_data.c.suite_id,
                execution_data.c.suite_name,
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id.label("status_id"),
                func.coalesce(Statuses.name, "unclassified").label("status_name"),
                Statuses.background_color,
                func.count().label("execution_count"),
                done_count.label("done_count"),
            )
            .select_from(execution_data)
            .outerjoin(
                activity,
                and_(
                    activity.c.run_id == execution_data.c.run_id,
                    activity.c.execution_id == execution_data.c.execution_id,
                ),
            )
            .outerjoin(Statuses, Statuses.id == execution_data.c.latest_status_id)
            .group_by(
                execution_data.c.category_id,
                execution_data.c.category_name,
                execution_data.c.suite_id,
                execution_data.c.suite_name,
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id,
                Statuses.name,
                Statuses.background_color,
            )
            .order_by(
                execution_data.c.category_id,
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id.is_(None),
                execution_data.c.latest_status_id,
            )
        )

    @staticmethod
    def _environment_aggregation_query(queries: dict[str, Any]) -> Select:
        execution_data = queries["execution_data"]
        activity = queries["activity"]
        done_count = func.sum(
            case(
                (
                    and_(
                        activity.c.execution_id.is_not(None),
                        execution_data.c.latest_completed_at.is_not(None),
                    ),
                    1,
                ),
                else_=0,
            )
        )
        return (
            select(
                execution_data.c.environment_shape_id,
                execution_data.c.latest_environment.label("environment"),
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id.label("status_id"),
                func.coalesce(Statuses.name, "unclassified").label("status_name"),
                Statuses.background_color,
                func.count().label("execution_count"),
                done_count.label("done_count"),
            )
            .select_from(execution_data)
            .outerjoin(
                activity,
                and_(
                    activity.c.run_id == execution_data.c.run_id,
                    activity.c.execution_id == execution_data.c.execution_id,
                ),
            )
            .outerjoin(Statuses, Statuses.id == execution_data.c.latest_status_id)
            .group_by(
                execution_data.c.environment_shape_id,
                execution_data.c.latest_environment,
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id,
                Statuses.name,
                Statuses.background_color,
            )
            .order_by(
                execution_data.c.environment_shape_id.is_not(None),
                execution_data.c.environment_shape_id,
                execution_data.c.latest_environment,
                execution_data.c.status_set_id,
                execution_data.c.latest_status_id.is_(None),
                execution_data.c.latest_status_id,
            )
        )

    @staticmethod
    def _run_execution_counts_query(queries: dict[str, Any]) -> Select:
        execution_data = queries["execution_data"]
        return (
            select(
                execution_data.c.run_id,
                func.count().label("all_execution_count"),
            )
            .group_by(execution_data.c.run_id)
        )

    @staticmethod
    def _user_aggregation_query(queries: dict[str, Any]) -> Select:
        activity = queries["activity"]
        intervals = queries["activity_intervals"]
        user_activity = (
            select(
                activity.c.run_id,
                activity.c.latest_assigned_to.label("user_id"),
                Users.first_name,
                Users.last_name,
                func.count().label("execution_count"),
                func.count()
                .filter(activity.c.latest_completed_at.is_not(None))
                .label("done_execution_count"),
                func.count()
                .filter(activity.c.timing_usable.is_(True))
                .label("usable_execution_count"),
                func.bool_or(
                    and_(
                        activity.c.timing_usable.is_(True),
                        activity.c.latest_running.is_(True),
                        activity.c.run_done_at.is_(None),
                    )
                ).label("timing_provisional"),
            )
            .select_from(activity)
            .join(Users, Users.id == activity.c.latest_assigned_to)
            .where(activity.c.latest_assigned_to.is_not(None))
            .group_by(
                activity.c.run_id,
                activity.c.latest_assigned_to,
                Users.first_name,
                Users.last_name,
            )
            .cte("user_activity")
        )
        user_effort = (
            select(
                intervals.c.run_id,
                intervals.c.assigned_to.label("user_id"),
                func.sum(
                    func.extract(
                        "epoch",
                        intervals.c.interval_end - intervals.c.interval_start,
                    )
                ).label("total_effort_seconds"),
            )
            .where(intervals.c.assigned_to.is_not(None))
            .group_by(intervals.c.run_id, intervals.c.assigned_to)
            .cte("user_effort")
        )
        ordered_intervals = (
            select(
                intervals,
                func.max(intervals.c.interval_end)
                .over(
                    partition_by=(intervals.c.run_id, intervals.c.assigned_to),
                    order_by=(intervals.c.interval_start, intervals.c.interval_end),
                    rows=(None, -1),
                )
                .label("previous_interval_end"),
            )
            .where(intervals.c.assigned_to.is_not(None))
            .cte("ordered_user_intervals")
        )
        interval_islands = (
            select(
                ordered_intervals,
                func.sum(
                    case(
                        (
                            or_(
                                ordered_intervals.c.previous_interval_end.is_(None),
                                ordered_intervals.c.interval_start
                                > ordered_intervals.c.previous_interval_end,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                )
                .over(
                    partition_by=(
                        ordered_intervals.c.run_id,
                        ordered_intervals.c.assigned_to,
                    ),
                    order_by=(
                        ordered_intervals.c.interval_start,
                        ordered_intervals.c.interval_end,
                    ),
                    rows=(None, 0),
                )
                .label("island_id"),
            )
            .cte("user_interval_islands")
        )
        user_interval_groups = (
            select(
                interval_islands.c.run_id,
                interval_islands.c.assigned_to.label("user_id"),
                interval_islands.c.island_id,
                func.min(interval_islands.c.interval_start).label(
                    "interval_start"
                ),
                func.max(interval_islands.c.interval_end).label("interval_end"),
            )
            .group_by(
                interval_islands.c.run_id,
                interval_islands.c.assigned_to,
                interval_islands.c.island_id,
            )
            .cte("user_interval_groups")
        )
        user_span = (
            select(
                user_interval_groups.c.run_id,
                user_interval_groups.c.user_id,
                func.sum(
                    func.extract(
                        "epoch",
                        user_interval_groups.c.interval_end
                        - user_interval_groups.c.interval_start,
                    )
                ).label("work_span_seconds"),
            )
            .group_by(
                user_interval_groups.c.run_id,
                user_interval_groups.c.user_id,
            )
            .cte("user_span_islands")
        )
        user_span_totals = (
            select(
                user_span.c.run_id,
                user_span.c.user_id,
                func.sum(user_span.c.work_span_seconds).label(
                    "work_span_seconds"
                ),
            )
            .group_by(user_span.c.run_id, user_span.c.user_id)
            .cte("user_span")
        )
        return (
            select(
                user_activity.c.run_id,
                user_activity.c.user_id,
                user_activity.c.first_name,
                user_activity.c.last_name,
                user_activity.c.done_execution_count,
                case(
                    (user_activity.c.usable_execution_count == 0, None),
                    else_=func.coalesce(
                        user_span_totals.c.work_span_seconds,
                        0.0,
                    ),
                ).label("work_span_seconds"),
                case(
                    (user_activity.c.usable_execution_count == 0, None),
                    else_=func.coalesce(
                        user_effort.c.total_effort_seconds,
                        0.0,
                    ),
                ).label("total_effort_seconds"),
                user_activity.c.execution_count,
                user_activity.c.usable_execution_count,
                func.coalesce(user_activity.c.timing_provisional, False).label(
                    "timing_provisional"
                ),
            )
            .select_from(user_activity)
            .outerjoin(
                user_effort,
                and_(
                    user_effort.c.run_id == user_activity.c.run_id,
                    user_effort.c.user_id == user_activity.c.user_id,
                ),
            )
            .outerjoin(
                user_span_totals,
                and_(
                    user_span_totals.c.run_id == user_activity.c.run_id,
                    user_span_totals.c.user_id == user_activity.c.user_id,
                ),
            )
            .order_by(user_activity.c.run_id, user_activity.c.user_id)
        )

    @staticmethod
    def _status_count(row: Mapping[str, Any]) -> ExecutionStatusCountResponse:
        return ExecutionStatusCountResponse(
            status_id=row["status_id"],
            status_name=row["status_name"],
            execution_count=row["execution_count"],
            background_color=row["background_color"],
        )

    @staticmethod
    def _status_sets(
        values: dict[int, list[ExecutionStatusCountResponse]],
    ) -> list[ExecutionStatusSetCountResponse]:
        return [
            ExecutionStatusSetCountResponse(
                status_set_id=status_set_id,
                statuses=statuses,
            )
            for status_set_id, statuses in sorted(values.items())
        ]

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
