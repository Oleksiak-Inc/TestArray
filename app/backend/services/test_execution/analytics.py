import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_execution.analytics import (
    CategoryExecutionAggregateResponse,
    ExecutionStatusCountResponse,
    ExecutionStatusSetCountResponse,
    ExecutionTimingCoverageResponse,
    EnvironmentExecutionAggregateResponse,
    ProjectRunUserAggregateResponse,
    RunCategoryAggregateResponse,
    RunEnvironmentAggregateResponse,
    UserRunExecutionAggregateResponse,
)
from app.backend.services.test_catalog.visibility_queries import (
    visible_categories_query,
)
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
    ProjectPermissionQueries,
)
from app.database.model.identity.users import Users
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


@dataclass
class _ExecutionHistory:
    execution_id: int
    status_set_id: int
    environment_shape_id: int | None
    category: Categories
    suite: TestSuites
    revisions: list["_RevisionData"] = field(default_factory=list)

    @property
    def latest(self) -> "_RevisionData":
        if not self.revisions:
            raise RuntimeError(
                f"Execution {self.execution_id} has no initial revision."
            )
        return self.revisions[-1]


@dataclass
class _RevisionData:
    revision_number: int
    action: str
    created_at: datetime
    running: bool
    started_at: datetime | None
    completed_at: datetime | None
    status_id: int | None
    assigned_to: int | None
    environment: dict[str, Any] | None


@dataclass
class _StatusCount:
    name: str
    background_color: str | None
    execution_count: int = 0


@dataclass
class _CategoryCounts:
    category: Categories
    suite: TestSuites
    done_execution_count: int = 0
    all_execution_count: int = 0
    status_sets: dict[int, dict[int | None, _StatusCount]] = field(
        default_factory=dict
    )


@dataclass
class _EnvironmentCounts:
    environment_shape_id: int | None
    environment: dict[str, Any] | None
    done_execution_count: int = 0
    all_execution_count: int = 0
    status_sets: dict[int, dict[int | None, _StatusCount]] = field(
        default_factory=dict
    )


@dataclass
class _UserCounts:
    execution_count: int = 0
    done_execution_count: int = 0
    usable_execution_count: int = 0
    intervals: list[tuple[datetime, datetime]] = field(default_factory=list)
    provisional: bool = False


@dataclass
class _TimingResult:
    usable: bool
    intervals: list[tuple[datetime, datetime]]
    provisional: bool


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
        readable_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        rows = self._execution_rows(
            filters=(
                Runs.id == run_id,
                Runs.project_id.in_(readable_project_ids),
            ),
            order_by=(Executions.id, ExecutionRevisions.revision_number),
        )
        if not rows:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )

        run = rows[0][0]
        histories = self._group_execution_histories(rows)
        has_completion_range = (
            completed_from is not None or completed_to is not None
        )
        activity_histories = [
            history
            for history in histories.values()
            if not has_completion_range
            or _completion_in_range(history, completed_from, completed_to)
        ]
        activity_history_ids = {
            history.execution_id for history in activity_histories
        }
        category_ids = {history.category.id for history in histories.values()}
        visible_category_ids = {
            category_id
            for (category_id,) in visible_categories_query(
                self.db,
                self.project_permission_queries,
                user_id,
            )
            .filter(Categories.id.in_(category_ids))
            .with_entities(Categories.id)
            .all()
        } if category_ids else set()
        if category_ids != visible_category_ids:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )

        status_ids = {
            history.latest.status_id
            for history in histories.values()
            if history.latest.status_id is not None
        }
        statuses_by_id = {
            status.id: status
            for status in self.db.query(Statuses)
            .filter(Statuses.id.in_(status_ids))
            .all()
        } if status_ids else {}

        counts_by_category: dict[int, _CategoryCounts] = {}
        all_execution_intervals: list[tuple[datetime, datetime]] = []
        usable_run_execution_count = 0
        provisional_run_timing = False
        query_time = datetime.now(timezone.utc)

        for history in histories.values():
            latest = history.latest
            if latest.status_id is not None:
                status = statuses_by_id.get(latest.status_id)
                if status is None or status.status_set_id != history.status_set_id:
                    raise RuntimeError(
                        "Execution revision status does not belong to its "
                        f"test-case version status set (execution {history.execution_id})."
                    )

            category = counts_by_category.setdefault(
                history.category.id,
                _CategoryCounts(
                    category=history.category,
                    suite=history.suite,
                ),
            )
            category.all_execution_count += 1
            if (
                history.latest.completed_at is not None
                and history.execution_id in activity_history_ids
            ):
                category.done_execution_count += 1
            status_counts = category.status_sets.setdefault(
                history.status_set_id,
                {},
            )
            status_id = latest.status_id
            status_name = (
                statuses_by_id[status_id].name
                if status_id is not None
                else "unclassified"
            )
            status_color = (
                statuses_by_id[status_id].background_color
                if status_id is not None
                else None
            )
            status_count = status_counts.setdefault(
                status_id,
                _StatusCount(
                    name=status_name,
                    background_color=status_color,
                ),
            )
            status_count.execution_count += 1

        for history in activity_histories:
            timing = _execution_timing(history, run, query_time)
            if timing.usable:
                usable_run_execution_count += 1
                all_execution_intervals.extend(timing.intervals)
                provisional_run_timing = (
                    provisional_run_timing or timing.provisional
                )

        timing_coverage = _timing_coverage(
            len(activity_histories),
            usable_run_execution_count,
        )
        run_span, total_effort = _aggregate_durations(
            all_execution_intervals,
            len(activity_histories),
            usable_run_execution_count,
        )

        categories = []
        for category_id, counts in sorted(counts_by_category.items()):
            status_sets = []
            for status_set_id, status_counts in sorted(counts.status_sets.items()):
                status_set_counts = [
                    ExecutionStatusCountResponse(
                        status_id=status_id,
                        status_name=status_count.name,
                        execution_count=status_count.execution_count,
                        background_color=status_count.background_color,
                    )
                    for status_id, status_count in sorted(
                        status_counts.items(),
                        key=lambda item: (
                            item[0] is None,
                            item[0] if item[0] is not None else 0,
                        ),
                    )
                ]
                status_sets.append(
                    ExecutionStatusSetCountResponse(
                        status_set_id=status_set_id,
                        statuses=status_set_counts,
                    )
                )
            categories.append(
                CategoryExecutionAggregateResponse(
                    category_id=category_id,
                    category_name=counts.category.name,
                    test_suite_id=counts.suite.id,
                    test_suite_name=counts.suite.name,
                    done_execution_count=counts.done_execution_count,
                    all_execution_count=counts.all_execution_count,
                    status_sets=status_sets,
                )
            )

        return [
            RunCategoryAggregateResponse(
                run_id=run.id,
                run_name=run.name,
                run_span_seconds=run_span,
                total_effort_seconds=total_effort,
                timing_provisional=provisional_run_timing,
                timing_coverage=timing_coverage,
                categories=categories,
            )
        ]

    def run_environments(
        self,
        run_id: int,
        user_id: int,
        completed_from: date | None = None,
        completed_to: date | None = None,
    ) -> list[RunEnvironmentAggregateResponse]:
        readable_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        rows = self._execution_rows(
            filters=(
                Runs.id == run_id,
                Runs.project_id.in_(readable_project_ids),
            ),
            order_by=(Executions.id, ExecutionRevisions.revision_number),
            include_environment=True,
        )
        if not rows:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )

        run = rows[0][0]
        histories = self._group_execution_histories(
            rows,
            include_environment=True,
        )
        category_ids = {history.category.id for history in histories.values()}
        visible_category_ids = {
            category_id
            for (category_id,) in visible_categories_query(
                self.db,
                self.project_permission_queries,
                user_id,
            )
            .filter(Categories.id.in_(category_ids))
            .with_entities(Categories.id)
            .all()
        } if category_ids else set()
        if category_ids != visible_category_ids:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )

        has_completion_range = (
            completed_from is not None or completed_to is not None
        )
        activity_history_ids = {
            history.execution_id
            for history in histories.values()
            if not has_completion_range
            or _completion_in_range(history, completed_from, completed_to)
        }
        activity_histories = [
            history
            for history in histories.values()
            if history.execution_id in activity_history_ids
        ]
        status_ids = {
            history.latest.status_id
            for history in histories.values()
            if history.latest.status_id is not None
        }
        statuses_by_id = {
            status.id: status
            for status in self.db.query(Statuses)
            .filter(Statuses.id.in_(status_ids))
            .all()
        } if status_ids else {}

        counts_by_environment: dict[
            tuple[int | None, str], _EnvironmentCounts
        ] = {}
        for history in histories.values():
            latest = history.latest
            if latest.status_id is not None:
                status = statuses_by_id.get(latest.status_id)
                if status is None or status.status_set_id != history.status_set_id:
                    raise RuntimeError(
                        "Execution revision status does not belong to its "
                        f"test-case version status set (execution {history.execution_id})."
                    )

            environment = latest.environment
            if environment is not None and not isinstance(environment, dict):
                raise RuntimeError(
                    f"Execution {history.execution_id} has an invalid environment."
                )
            environment_key = json.dumps(
                environment,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
            group_key = (history.environment_shape_id, environment_key)
            counts = counts_by_environment.setdefault(
                group_key,
                _EnvironmentCounts(
                    environment_shape_id=history.environment_shape_id,
                    environment=environment,
                ),
            )
            counts.all_execution_count += 1
            if (
                latest.completed_at is not None
                and history.execution_id in activity_history_ids
            ):
                counts.done_execution_count += 1
            status_counts = counts.status_sets.setdefault(
                history.status_set_id,
                {},
            )
            status_id = latest.status_id
            status_count = status_counts.setdefault(
                status_id,
                _StatusCount(
                    name=(
                        statuses_by_id[status_id].name
                        if status_id is not None
                        else "unclassified"
                    ),
                    background_color=(
                        statuses_by_id[status_id].background_color
                        if status_id is not None
                        else None
                    ),
                ),
            )
            status_count.execution_count += 1

        environments = []
        for _, counts in sorted(
            counts_by_environment.items(),
            key=lambda item: (
                item[0][0] is not None,
                item[0][0] or 0,
                item[0][1],
            ),
        ):
            status_sets = _status_set_responses(counts.status_sets)
            environments.append(
                EnvironmentExecutionAggregateResponse(
                    environment_shape_id=counts.environment_shape_id,
                    environment=counts.environment,
                    done_execution_count=counts.done_execution_count,
                    all_execution_count=counts.all_execution_count,
                    status_sets=status_sets,
                )
            )

        query_time = datetime.now(timezone.utc)
        all_execution_intervals: list[tuple[datetime, datetime]] = []
        usable_execution_count = 0
        timing_provisional = False
        for history in activity_histories:
            timing = _execution_timing(history, run, query_time)
            if timing.usable:
                usable_execution_count += 1
                all_execution_intervals.extend(timing.intervals)
                timing_provisional = timing_provisional or timing.provisional
        timing_coverage = _timing_coverage(
            len(activity_histories),
            usable_execution_count,
        )
        run_span, total_effort = _aggregate_durations(
            all_execution_intervals,
            len(activity_histories),
            usable_execution_count,
        )

        return [
            RunEnvironmentAggregateResponse(
                run_id=run.id,
                run_name=run.name,
                run_span_seconds=run_span,
                total_effort_seconds=total_effort,
                timing_provisional=timing_provisional,
                timing_coverage=timing_coverage,
                environments=environments,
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
        rows = self._execution_rows(
            filters=(Runs.project_id == project_id,),
            order_by=(
                Runs.id,
                Executions.id,
                ExecutionRevisions.revision_number,
            ),
        )

        runs: dict[int, Runs] = {}
        histories = self._group_execution_histories(rows)
        histories_by_run_id: dict[int, list[_ExecutionHistory]] = defaultdict(list)
        history_ids_by_run_id: dict[int, set[int]] = defaultdict(set)
        for row in rows:
            run, execution_id = row[0], row[1]
            runs[run.id] = run
            if (
                execution_id is not None
                and execution_id not in history_ids_by_run_id[run.id]
            ):
                histories_by_run_id[run.id].append(histories[execution_id])
                history_ids_by_run_id[run.id].add(execution_id)

        has_completion_range = (
            completed_from is not None or completed_to is not None
        )
        activity_histories_by_run_id = histories_by_run_id
        if has_completion_range:
            activity_histories_by_run_id = {
                run_id: [
                    history
                    for history in run_histories
                    if _completion_in_range(
                        history,
                        completed_from,
                        completed_to,
                    )
                ]
                for run_id, run_histories in histories_by_run_id.items()
            }
        assignee_ids = {
            history.latest.assigned_to
            for run_histories in activity_histories_by_run_id.values()
            for history in run_histories
            if history.latest.assigned_to is not None
        }
        users_by_id = {
            user.id: user
            for user in self.db.query(Users)
            .filter(Users.id.in_(assignee_ids))
            .all()
        } if assignee_ids else {}

        query_time = datetime.now(timezone.utc)
        responses = []
        for run_id, run in sorted(runs.items()):
            run_histories = histories_by_run_id.get(run_id, [])
            activity_histories = activity_histories_by_run_id.get(run_id, [])
            run_done_count = len(activity_histories) if has_completion_range else sum(
                history.latest.completed_at is not None
                for history in activity_histories
            )
            run_intervals: list[tuple[datetime, datetime]] = []
            run_usable_count = 0
            run_provisional = False
            users: dict[int, _UserCounts] = {}

            for history in activity_histories:
                latest = history.latest
                timing = _execution_timing(history, run, query_time)
                if timing.usable:
                    run_usable_count += 1
                    run_intervals.extend(timing.intervals)
                    run_provisional = run_provisional or timing.provisional

                assignee_id = latest.assigned_to
                if assignee_id is None:
                    continue
                if assignee_id not in users_by_id:
                    raise RuntimeError(
                        f"Execution {history.execution_id} references a missing assignee."
                    )
                user_data = users.setdefault(
                    assignee_id,
                    _UserCounts(),
                )
                user_data.execution_count += 1
                if latest.completed_at is not None:
                    user_data.done_execution_count += 1
                if timing.usable:
                    user_data.usable_execution_count += 1
                    user_data.intervals.extend(timing.intervals)
                    user_data.provisional = (
                        user_data.provisional or timing.provisional
                    )

            run_span, run_effort = _aggregate_durations(
                run_intervals,
                len(activity_histories),
                run_usable_count,
            )
            user_responses = []
            for assignee_id, user_data in sorted(users.items()):
                work_span, effort = _aggregate_durations(
                    user_data.intervals,
                    user_data.execution_count,
                    user_data.usable_execution_count,
                )
                assignee = users_by_id[assignee_id]
                user_responses.append(
                    UserRunExecutionAggregateResponse(
                        user_id=assignee_id,
                        user_name=f"{assignee.first_name} {assignee.last_name}".strip(),
                        done_execution_count=user_data.done_execution_count,
                        work_span_seconds=work_span,
                        total_effort_seconds=effort,
                        timing_provisional=user_data.provisional,
                        timing_coverage=_timing_coverage(
                            user_data.execution_count,
                            user_data.usable_execution_count,
                        ),
                    )
                )

            responses.append(
                ProjectRunUserAggregateResponse(
                    project_id=project_id,
                    run_id=run.id,
                    run_name=run.name,
                    done_execution_count=run_done_count,
                    all_execution_count=len(run_histories),
                    run_span_seconds=run_span,
                    total_effort_seconds=run_effort,
                    timing_provisional=run_provisional,
                    timing_coverage=_timing_coverage(
                        len(activity_histories),
                        run_usable_count,
                    ),
                    users=user_responses,
                )
            )
        return responses

    def _execution_rows(self, filters, order_by, include_environment=False):
        columns = (
            Runs,
            Executions.id,
            TestCaseVersions.status_set_id,
            TestCaseVersions.environment_shape_id,
            Categories,
            TestSuites,
            ExecutionRevisions.revision_number,
            ExecutionRevisions.action,
            ExecutionRevisions.created_at,
            ExecutionRevisions.running,
            ExecutionRevisions.started_at,
            ExecutionRevisions.completed_at,
            ExecutionRevisions.status_id,
            ExecutionRevisions.assigned_to,
        )
        if include_environment:
            columns += (ExecutionRevisions.environment,)
        return (
            self.db.query(*columns)
            .outerjoin(Executions, Executions.run_id == Runs.id)
            .outerjoin(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .outerjoin(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .outerjoin(Categories, Categories.id == TestCases.category_id)
            .outerjoin(TestSuites, TestSuites.id == Categories.test_suite_id)
            .outerjoin(
                ExecutionRevisions,
                ExecutionRevisions.execution_id == Executions.id,
            )
            .filter(*filters)
            .order_by(*order_by)
            .all()
        )

    @staticmethod
    def _group_execution_histories(
        rows,
        include_environment: bool = False,
    ) -> dict[int, _ExecutionHistory]:
        histories: dict[int, _ExecutionHistory] = {}
        for row in rows:
            (
                _,
                execution_id,
                status_set_id,
                environment_shape_id,
                category,
                suite,
                revision_number,
                action,
                created_at,
                running,
                started_at,
                completed_at,
                status_id,
                assigned_to,
                *revision_extra,
            ) = row
            environment = revision_extra[0] if include_environment else None
            if execution_id is None:
                continue
            if status_set_id is None or category is None or suite is None:
                raise RuntimeError(
                    f"Execution {execution_id} has incomplete catalog references."
                )
            history = histories.get(execution_id)
            if history is None:
                history = _ExecutionHistory(
                    execution_id=execution_id,
                    status_set_id=status_set_id,
                    environment_shape_id=environment_shape_id,
                    category=category,
                    suite=suite,
                )
                histories[execution_id] = history
            if revision_number is not None:
                history.revisions.append(
                    _RevisionData(
                        revision_number=revision_number,
                        action=action,
                        created_at=created_at,
                        running=running,
                        started_at=started_at,
                        completed_at=completed_at,
                        status_id=status_id,
                        assigned_to=assigned_to,
                        environment=environment,
                    )
                )
        return histories


def _status_set_responses(
    status_sets: dict[int, dict[int | None, _StatusCount]],
) -> list[ExecutionStatusSetCountResponse]:
    return [
        ExecutionStatusSetCountResponse(
            status_set_id=status_set_id,
            statuses=[
                ExecutionStatusCountResponse(
                    status_id=status_id,
                    status_name=status_count.name,
                    execution_count=status_count.execution_count,
                    background_color=status_count.background_color,
                )
                for status_id, status_count in sorted(
                    status_counts.items(),
                    key=lambda item: (
                        item[0] is None,
                        item[0] if item[0] is not None else 0,
                    ),
                )
            ],
        )
        for status_set_id, status_counts in sorted(status_sets.items())
    ]


def _execution_timing(
    history: _ExecutionHistory,
    run: Runs,
    query_time: datetime,
) -> _TimingResult:
    revisions = history.revisions
    if not revisions:
        return _TimingResult(usable=False, intervals=[], provisional=False)

    run_start = _utc(run.started_at) if run.started_at is not None else None
    run_end = _utc(run.done_at) if run.done_at is not None else _utc(query_time)
    if run_start is None:
        if any(
            revision.started_at is not None or revision.running
            for revision in revisions
        ):
            return _TimingResult(usable=False, intervals=[], provisional=False)
        return _TimingResult(usable=True, intervals=[], provisional=False)
    if (
        revisions[0].action == "legacy_snapshot"
        and revisions[0].started_at is not None
    ):
        return _TimingResult(usable=False, intervals=[], provisional=False)

    active_start: datetime | None = None
    was_running = False
    started_once = False
    intervals: list[tuple[datetime, datetime]] = []
    provisional = False

    for revision in revisions:
        is_running = revision.running
        if is_running and not was_running:
            start_at = (
                revision.started_at
                if not started_once
                else revision.created_at
            )
            if start_at is None:
                return _TimingResult(
                    usable=False,
                    intervals=[],
                    provisional=False,
                )
            active_start = _utc(start_at)
            started_once = True
        elif was_running and not is_running:
            if active_start is None:
                return _TimingResult(
                    usable=False,
                    intervals=[],
                    provisional=False,
                )
            end_at = (
                revision.completed_at
                if revision.action == "completed"
                and revision.completed_at is not None
                else revision.created_at
            )
            interval = _clip_interval(
                active_start,
                _utc(end_at),
                run_start,
                run_end,
            )
            if interval is not None:
                intervals.append(interval)
            active_start = None

        if revision.started_at is not None:
            started_once = True
        was_running = is_running

    if was_running:
        if active_start is None:
            return _TimingResult(
                usable=False,
                intervals=[],
                provisional=False,
            )
        provisional = run.done_at is None
        interval = _clip_interval(active_start, run_end, run_start, run_end)
        if interval is not None:
            intervals.append(interval)

    return _TimingResult(
        usable=True,
        intervals=intervals,
        provisional=provisional,
    )


def _clip_interval(
    start: datetime,
    end: datetime,
    run_start: datetime,
    run_end: datetime,
) -> tuple[datetime, datetime] | None:
    clipped_start = max(start, run_start)
    clipped_end = min(end, run_end)
    if clipped_end <= clipped_start:
        return None
    return clipped_start, clipped_end


def _aggregate_durations(
    intervals: list[tuple[datetime, datetime]],
    execution_count: int,
    usable_execution_count: int,
) -> tuple[float | None, float | None]:
    if execution_count == 0:
        return 0.0, 0.0
    if usable_execution_count == 0:
        return None, None

    ordered = sorted(intervals)
    total_effort = sum((end - start).total_seconds() for start, end in ordered)
    span = 0.0
    if ordered:
        merged_start, merged_end = ordered[0]
        for start, end in ordered[1:]:
            if start <= merged_end:
                merged_end = max(merged_end, end)
            else:
                span += (merged_end - merged_start).total_seconds()
                merged_start, merged_end = start, end
        span += (merged_end - merged_start).total_seconds()
    return span, total_effort


def _timing_coverage(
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


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _completion_in_range(
    history: _ExecutionHistory,
    completed_from: date | None,
    completed_to: date | None,
) -> bool:
    completed_at = history.latest.completed_at
    if completed_at is None:
        return False
    completion_date = _utc(completed_at).date()
    return (
        (completed_from is None or completion_date >= completed_from)
        and (completed_to is None or completion_date <= completed_to)
    )