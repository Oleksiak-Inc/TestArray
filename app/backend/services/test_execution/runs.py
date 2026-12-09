from copy import deepcopy
import base64
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from sqlalchemy import String, and_, case, cast, false, func, or_, true
from sqlalchemy.orm import Session, aliased, joinedload

from app.backend.library.execution_states import ExecutionState
from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_catalog.statuses import StatusResponse
from app.backend.schemas.test_execution.runs import (
    CompactExecutionResponse,
    CompactExecutionTestCaseVersion,
    ExecutionAssigneeOption,
    ExecutionCategoryOption,
    ExecutionEnvironmentOption,
    ExecutionFilterOptionsResponse,
    ExecutionFilterOptionsServiceRequest,
    ExecutionPageFilters,
    ExecutionPageResponse,
    ExecutionPageServiceRequest,
    ExecutionRefreshResponse,
    ExecutionRefreshServiceRequest,
    ExecutionReadResponse,
    ExecutionSuiteOption,
    RunCreateResponse,
    RunCreateServiceRequest,
    RunDoneResponse,
    RunDoneServiceRequest,
    RunExecutionData,
    RunPopulateResponse,
    RunPopulateServiceRequest,
    RunQueryServiceRequest,
    RunResponse,
    RunStartServiceRequest,
    RunTestCaseVersionResponse,
    RunWithExecutionsQueryServiceRequest,
    RunWithExecutionsResponse,
)
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
    ProjectPermissionQueries,
)
from app.backend.services.test_catalog.visibility_queries import (
    visible_test_case_versions_query,
)
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.statuses import Statuses
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites
from app.database.model.identity.users import Users
from app.database.model.test_execution.executions import Executions
from app.database.model.test_execution.execution_revisions import (
    ExecutionRevisions,
)
from app.database.model.test_execution.runs import Runs
from app.database.model.test_catalog.environment_shapes import EnvironmentShapes


class RunService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def create(self, request: RunCreateServiceRequest) -> RunCreateResponse:
        self.project_permission_queries.require_projects(
            {request.run.project_id},
            request.user_id,
            ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
        )
        requested_version_ids = {
            version_id
            for group in request.groups
            for version_id in group.test_case_version_ids
        }
        case_ids = {
            test_case_id
            for (test_case_id,) in (
                self.db.query(TestCaseVersions.test_case_id)
                .filter(TestCaseVersions.id.in_(requested_version_ids))
                .all()
            )
        }
        if case_ids:
            self.db.query(TestCases.id).filter(
                TestCases.id.in_(case_ids)
            ).with_for_update().all()

        versions = (
            visible_test_case_versions_query(
                self.db,
                self.project_permission_queries,
                request.user_id,
            )
            .filter(TestCaseVersions.id.in_(requested_version_ids))
            .options(
                joinedload(TestCaseVersions.test_case)
                .joinedload(TestCases.category)
                .joinedload(Categories.test_suite),
                joinedload(TestCaseVersions.environment_shape),
            )
            .all()
        )
        versions_by_id = {version.id: version for version in versions}
        if requested_version_ids != versions_by_id.keys():
            raise ValueError(
                "One or more test-case versions do not exist or are not visible."
            )

        restricted_project_ids = {
            version.test_case.category.test_suite.project_id
            for version in versions
            if version.test_case.category.test_suite.project_id is not None
        }
        self.project_permission_queries.require_projects(
            restricted_project_ids,
            request.user_id,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
        )

        execution_data: list[RunExecutionData] = []
        for group in request.groups:
            for environment_index in group.environment_indices:
                if (
                    environment_index < 0
                    or environment_index >= len(request.environments)
                ):
                    raise ValueError(
                        f"Environment index {environment_index} is out of range."
                    )
                environment = request.environments[environment_index].data
                for version_id in group.test_case_version_ids:
                    version = versions_by_id[version_id]
                    shape = version.environment_shape
                    if shape is None:
                        if version.environment_shape_id is not None:
                            raise RuntimeError(
                                "Environment shape is missing for test-case version "
                                f"{version.id}."
                            )
                        if environment is not None:
                            raise ValueError(
                                "Test-case version "
                                f"{version.id} does not accept environment data."
                            )
                    else:
                        try:
                            Draft202012Validator(
                                shape.environment_shape
                            ).validate(environment)
                        except JsonSchemaValidationError as exc:
                            raise ValueError(
                                "Invalid environment data for test-case version "
                                f"{version.id}: {exc.message}"
                            ) from exc
                    execution_data.append(
                        RunExecutionData(
                            test_case_version_id=version_id,
                            environment=deepcopy(environment),
                        )
                    )

        if not execution_data:
            raise ValueError("A run must contain at least one execution.")

        run = Runs(
            name=request.run.name,
            project_id=request.run.project_id,
            created_by=request.user_id,
        )
        try:
            self.db.add(run)
            self.db.flush()
            executions = [
                Executions(
                    run_id=run.id,
                    test_case_version_id=execution_data_item.test_case_version_id,
                    created_by=request.user_id,
                )
                for execution_data_item in execution_data
            ]
            self.db.add_all(executions)
            self.db.flush()
            for execution, execution_data_item in zip(
                executions,
                execution_data,
                strict=True,
            ):
                state_fields = (
                    "assigned_to",
                    "started_at",
                    "started_by",
                    "completed_at",
                    "completed_by",
                    "running",
                    "state",
                    "status_id",
                    "actual_result",
                    "environment",
                    "valid",
                )
                state: dict[str, Any] = {}
                for field in state_fields:
                    if field == "environment":
                        state[field] = deepcopy(execution_data_item.environment)
                    elif field == "running":
                        state[field] = False
                    elif field == "state":
                        state[field] = ExecutionState.NOT_STARTED
                    else:
                        state[field] = None if field != "valid" else True
                revision_number = (
                    self.db.query(
                        func.coalesce(
                            func.max(ExecutionRevisions.revision_number),
                            0,
                        )
                    )
                    .filter(ExecutionRevisions.execution_id == execution.id)
                    .scalar()
                    + 1
                )
                execution.timeline_sequence += 1
                revision = ExecutionRevisions(
                    execution_id=execution.id,
                    revision_number=revision_number,
                    timeline_sequence=execution.timeline_sequence,
                    action="created",
                    created_at=datetime.now(timezone.utc),
                    created_by=request.user_id,
                    **state,
                )
                self.db.add(revision)
                self.db.flush()
            response = RunCreateResponse(
                id=run.id,
                name=run.name,
                project_id=run.project_id,
                execution_ids=[execution.id for execution in executions],
                created_at=run.created_at,
                created_by=run.created_by,
                started_at=run.started_at,
                started_by=run.started_by,
                done_at=run.done_at,
                done_by=run.done_by,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return response

    def populate(
        self,
        request: RunPopulateServiceRequest,
    ) -> RunPopulateResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
        )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )
        if run.done_at is not None:
            raise ValueError("A closed run cannot be populated.")

        requested_version_ids = {
            version_id
            for group in request.groups
            for version_id in group.test_case_version_ids
        }
        case_ids = {
            test_case_id
            for (test_case_id,) in (
                self.db.query(TestCaseVersions.test_case_id)
                .filter(TestCaseVersions.id.in_(requested_version_ids))
                .all()
            )
        }
        if case_ids:
            self.db.query(TestCases.id).filter(
                TestCases.id.in_(case_ids)
            ).with_for_update().all()

        versions = (
            visible_test_case_versions_query(
                self.db,
                self.project_permission_queries,
                request.user_id,
            )
            .filter(TestCaseVersions.id.in_(requested_version_ids))
            .options(
                joinedload(TestCaseVersions.test_case)
                .joinedload(TestCases.category)
                .joinedload(Categories.test_suite),
                joinedload(TestCaseVersions.environment_shape),
            )
            .all()
        )
        versions_by_id = {version.id: version for version in versions}
        if requested_version_ids != versions_by_id.keys():
            raise ValueError(
                "One or more test-case versions do not exist or are not visible."
            )

        restricted_project_ids = {
            version.test_case.category.test_suite.project_id
            for version in versions
            if version.test_case.category.test_suite.project_id is not None
        }
        self.project_permission_queries.require_projects(
            restricted_project_ids,
            request.user_id,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
        )

        execution_data: list[RunExecutionData] = []
        for group in request.groups:
            for environment_index in group.environment_indices:
                if (
                    environment_index < 0
                    or environment_index >= len(request.environments)
                ):
                    raise ValueError(
                        f"Environment index {environment_index} is out of range."
                    )
                environment = request.environments[environment_index].data
                for version_id in group.test_case_version_ids:
                    version = versions_by_id[version_id]
                    shape = version.environment_shape
                    if shape is None:
                        if version.environment_shape_id is not None:
                            raise RuntimeError(
                                "Environment shape is missing for test-case version "
                                f"{version.id}."
                            )
                        if environment is not None:
                            raise ValueError(
                                "Test-case version "
                                f"{version.id} does not accept environment data."
                            )
                    else:
                        try:
                            Draft202012Validator(
                                shape.environment_shape
                            ).validate(environment)
                        except JsonSchemaValidationError as exc:
                            raise ValueError(
                                "Invalid environment data for test-case version "
                                f"{version.id}: {exc.message}"
                            ) from exc
                    execution_data.append(
                        RunExecutionData(
                            test_case_version_id=version_id,
                            environment=deepcopy(environment),
                        )
                    )

        if not execution_data:
            raise ValueError("A run must contain at least one execution.")
        try:
            executions = [
                Executions(
                    run_id=run.id,
                    test_case_version_id=execution_data_item.test_case_version_id,
                    created_by=request.user_id,
                )
                for execution_data_item in execution_data
            ]
            self.db.add_all(executions)
            self.db.flush()
            for execution, execution_data_item in zip(
                executions,
                execution_data,
                strict=True,
            ):
                state_fields = (
                    "assigned_to",
                    "started_at",
                    "started_by",
                    "completed_at",
                    "completed_by",
                    "running",
                    "state",
                    "status_id",
                    "actual_result",
                    "environment",
                    "valid",
                )
                state: dict[str, Any] = {}
                for field in state_fields:
                    if field == "environment":
                        state[field] = deepcopy(execution_data_item.environment)
                    elif field == "running":
                        state[field] = False
                    elif field == "state":
                        state[field] = ExecutionState.NOT_STARTED
                    else:
                        state[field] = None if field != "valid" else True
                revision_number = (
                    self.db.query(
                        func.coalesce(
                            func.max(ExecutionRevisions.revision_number),
                            0,
                        )
                    )
                    .filter(ExecutionRevisions.execution_id == execution.id)
                    .scalar()
                    + 1
                )
                execution.timeline_sequence += 1
                revision = ExecutionRevisions(
                    execution_id=execution.id,
                    revision_number=revision_number,
                    timeline_sequence=execution.timeline_sequence,
                    action="created",
                    created_at=datetime.now(timezone.utc),
                    created_by=request.user_id,
                    **state,
                )
                self.db.add(revision)
                self.db.flush()
            response = RunPopulateResponse(
                run_id=run.id,
                execution_ids=[execution.id for execution in executions],
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def _query_matching_runs(
        self,
        request: RunQueryServiceRequest | RunWithExecutionsQueryServiceRequest,
    ) -> list[Runs]:
        if not request.queries:
            return []

        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        alternatives = []
        for query_request in request.queries:
            conditions = []
            if query_request.run_id is not None:
                conditions.append(Runs.id.in_(query_request.run_id))
            if query_request.run_name is not None:
                conditions.append(Runs.name.in_(query_request.run_name))
            if query_request.project_id is not None:
                conditions.append(Runs.project_id.in_(query_request.project_id))
            alternatives.append(and_(*conditions) if conditions else true())

        runs = (
            self.db.query(Runs)
            .filter(
                Runs.project_id.in_(accessible_project_ids),
                or_(*alternatives),
            )
            .order_by(Runs.id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        return runs

    def query(
        self,
        request: RunQueryServiceRequest,
    ) -> list[RunResponse]:
        return [
            RunResponse(
                id=run.id,
                name=run.name,
                project_id=run.project_id,
                created_at=run.created_at,
                created_by=run.created_by,
                started_at=run.started_at,
                started_by=run.started_by,
                done_at=run.done_at,
                done_by=run.done_by,
            )
            for run in self._query_matching_runs(request)
        ]

    def query_with_executions(
        self,
        request: RunWithExecutionsQueryServiceRequest,
    ) -> list[RunWithExecutionsResponse]:
        runs = self._query_matching_runs(request)
        if not runs:
            return []

        run_ids = [run.id for run in runs]
        assignee = aliased(Users)
        latest_revision_number = (
            self.db.query(func.max(ExecutionRevisions.revision_number))
            .filter(ExecutionRevisions.execution_id == Executions.id)
            .correlate(Executions)
            .scalar_subquery()
        )
        execution_rows = (
            self.db.query(
                Executions,
                TestCaseVersions,
                TestSuites.name,
                ExecutionRevisions,
                assignee.first_name,
                assignee.last_name,
                assignee.email,
            )
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .join(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .join(
                ExecutionRevisions,
                and_(
                    ExecutionRevisions.execution_id == Executions.id,
                    ExecutionRevisions.revision_number
                    == latest_revision_number,
                ),
            )
            .outerjoin(assignee, assignee.id == ExecutionRevisions.assigned_to)
            .filter(Executions.run_id.in_(run_ids))
            .order_by(Executions.run_id, Executions.id)
            .all()
        )
        version_ids = {
            version.id
            for _, version, _, _, _, _, _ in execution_rows
        }
        visible_versions = (
            self.db.query(TestCaseVersions)
            .filter(TestCaseVersions.id.in_(version_ids))
            .options(
                joinedload(TestCaseVersions.environment_shape),
                joinedload(TestCaseVersions.test_case)
                .joinedload(TestCases.category)
                .joinedload(Categories.test_suite),
            )
            .all()
            if version_ids
            else []
        )
        visible_versions_by_id = {
            version.id: version
            for version in visible_versions
        }
        status_set_ids = {
            version.status_set_id
            for version in visible_versions
        }
        statuses_by_set_id: dict[int, list[StatusResponse]] = {
            status_set_id: []
            for status_set_id in status_set_ids
        }
        if status_set_ids:
            statuses = (
                self.db.query(Statuses)
                .filter(Statuses.status_set_id.in_(status_set_ids))
                .order_by(Statuses.status_set_id, Statuses.id)
                .all()
            )
            for status in statuses:
                statuses_by_set_id[status.status_set_id].append(
                    StatusResponse(
                        id=status.id,
                        name=status.name,
                        description=status.description,
                        background_color=status.background_color,
                        detail_color=status.detail_color,
                    )
                )

        executions_by_run_id: dict[int, list[ExecutionReadResponse]] = {
            run_id: [] for run_id in run_ids
        }
        for (
            execution,
            version,
            test_suite_name,
            revision,
            assignee_first_name,
            assignee_last_name,
            assignee_email,
        ) in execution_rows:
            visible_version = visible_versions_by_id.get(version.id)
            version_response = (
                RunTestCaseVersionResponse(
                    id=visible_version.id,
                    test_case_id=visible_version.test_case_id,
                    created_by=visible_version.created_by,
                    category_id=visible_version.test_case.category_id,
                    category_name=visible_version.test_case.category.name,
                    test_suite_name=visible_version.test_case.category.test_suite.name,
                    status_set_id=visible_version.status_set_id,
                    environment_shape_id=visible_version.environment_shape_id,
                    environment_shape=(
                        visible_version.environment_shape.environment_shape
                        if visible_version.environment_shape is not None
                        else None
                    ),
                    release_ready=visible_version.release_ready,
                    parent_version_id=visible_version.parent_version_id,
                    copied_from_version_id=visible_version.copied_from_version_id,
                    name=visible_version.name,
                    description=visible_version.description,
                    steps=visible_version.steps,
                    expected_result=visible_version.expected_result,
                    created_at=visible_version.created_at,
                    statuses=statuses_by_set_id[visible_version.status_set_id],
                )
                if visible_version is not None
                else None
            )
            executions_by_run_id[execution.run_id].append(
                ExecutionReadResponse(
                    id=execution.id,
                    run_id=execution.run_id,
                    test_case_version_id=execution.test_case_version_id,
                    test_suite_name=test_suite_name,
                    environment=revision.environment,
                    created_by=execution.created_by,
                    started_by=revision.started_by,
                    assigned_to=revision.assigned_to,
                    assigned_to_first_name=assignee_first_name,
                    assigned_to_last_name=assignee_last_name,
                    assigned_to_email=assignee_email,
                    status_id=revision.status_id,
                    valid=revision.valid,
                    actual_result=revision.actual_result,
                    started_at=revision.started_at,
                    completed_at=revision.completed_at,
                    completed_by=revision.completed_by,
                    running=revision.running,
                    state=revision.state,
                    revision_number=revision.revision_number,
                    revision_created_by=revision.created_by,
                    revision_created_at=revision.created_at,
                    test_case_version=version_response,
                )
            )

        return [
            RunWithExecutionsResponse(
                id=run.id,
                name=run.name,
                project_id=run.project_id,
                created_at=run.created_at,
                created_by=run.created_by,
                started_at=run.started_at,
                started_by=run.started_by,
                done_at=run.done_at,
                done_by=run.done_by,
                executions=executions_by_run_id[run.id],
            )
            for run in runs
        ]

    def execution_filter_options(
        self,
        request: ExecutionFilterOptionsServiceRequest,
    ) -> ExecutionFilterOptionsResponse:
        run = self._require_readable_run(request.run_id, request.user_id)
        query = self._compact_execution_query(request.run_id, request.user_id)
        total_execution_count, completed_count = query.with_entities(
            func.count(Executions.id),
            func.coalesce(
                func.sum(
                    case((ExecutionRevisions.completed_at.is_not(None), 1), else_=0)
                ),
                0,
            ),
        ).first()
        environment_rows = (
            query.with_entities(
                TestCaseVersions.environment_shape_id,
                EnvironmentShapes.environment_shape,
                ExecutionRevisions.environment,
                func.count(Executions.id),
            )
            .group_by(
                TestCaseVersions.environment_shape_id,
                EnvironmentShapes.environment_shape,
                ExecutionRevisions.environment,
            )
            .all()
        )
        suite_rows = (
            query.with_entities(TestSuites.id, TestSuites.name)
            .distinct()
            .all()
        )
        category_rows = (
            query.with_entities(
                Categories.id,
                Categories.name,
                TestSuites.id,
            )
            .distinct()
            .all()
        )
        assignee_rows = (
            query.with_entities(
                ExecutionRevisions.assigned_to,
                Users.first_name,
                Users.last_name,
                Users.email,
            )
            .distinct()
            .all()
        )
        if not any(row[0] is None for row in assignee_rows):
            assignee_rows.append((None, None, None, None))

        environment_options = [
            ExecutionEnvironmentOption(
                group_id=self._environment_group_id(shape_id, environment),
                environment_shape_id=shape_id,
                environment_shape=environment_shape,
                environment=environment,
                label=self._environment_label(environment),
                execution_count=count,
            )
            for option in sorted(
                environment_rows,
                key=lambda row: (
                    row[0] is not None,
                    row[0] or 0,
                    self._environment_label(row[2]).casefold(),
                    self._environment_group_id(row[0], row[2]),
                ),
            )
            for shape_id, environment_shape, environment, count in [option]
        ]
        assignee_options = [
            ExecutionAssigneeOption(
                id=user_id,
                label=(
                    "UNASSIGNED"
                    if user_id is None
                    else " ".join(
                        value for value in (first_name, last_name) if value
                    )
                    or email
                    or f"USER {user_id}"
                ),
                email=email,
            )
            for user_id, first_name, last_name, email in sorted(
                assignee_rows,
                key=lambda item: (
                    item[0] is not None,
                    " ".join(
                        value for value in (item[1], item[2]) if value
                    ).casefold(),
                ),
            )
        ]
        return ExecutionFilterOptionsResponse(
            run_id=run.id,
            total_execution_count=total_execution_count,
            completed_execution_count=completed_count,
            environments=environment_options,
            suites=[
                ExecutionSuiteOption(id=suite_id, name=name)
                for suite_id, name in sorted(
                    suite_rows,
                    key=lambda item: item[1].casefold(),
                )
            ],
            categories=[
                ExecutionCategoryOption(
                    id=category_id,
                    name=name,
                    suite_id=suite_id,
                )
                for category_id, name, suite_id in sorted(
                    category_rows,
                    key=lambda item: item[1].casefold(),
                )
            ],
            assignees=assignee_options,
        )

    def query_execution_page(
        self,
        request: ExecutionPageServiceRequest,
    ) -> ExecutionPageResponse:
        self._require_readable_run(request.run_id, request.user_id)
        filters = request.filters
        groups_query = self._filtered_execution_query(
            run_id=request.run_id,
            user_id=request.user_id,
            filters=filters,
        )
        group_environment = cast(ExecutionRevisions.environment, String)
        groups = (
            groups_query.with_entities(
                TestCaseVersions.environment_shape_id,
                group_environment,
                ExecutionRevisions.environment,
                func.count(Executions.id),
            )
            .group_by(
                TestCaseVersions.environment_shape_id,
                group_environment,
                ExecutionRevisions.environment,
            )
            .all()
        )
        ordered_groups = sorted(
            [
                (shape_id, environment, environment_value, int(count))
                for shape_id, environment, environment_value, count in groups
            ],
            key=lambda item: self._group_sort_key(item[0], item[1]),
        )
        direction = "next"
        boundary = None
        fingerprint = self._filter_fingerprint(filters.model_dump())
        if request.cursor:
            cursor = self._decode_cursor(request.cursor)
            if (
                cursor.get("run_id") != request.run_id
                or cursor.get("filters") != fingerprint
                or cursor.get("version") != 1
                or cursor.get("direction") not in {"next", "previous"}
            ):
                raise ValueError("Invalid or stale execution page cursor.")
            direction = cursor["direction"]
            boundary = (
                cursor.get("shape_id"),
                cursor.get("environment_text"),
            )

        if boundary is None:
            eligible_groups = ordered_groups
        elif direction == "next":
            eligible_groups = [
                group
                for group in ordered_groups
                if self._group_sort_key(group[0], group[1])
                > self._group_sort_key(boundary[0], boundary[1])
            ]
        else:
            eligible_groups = [
                group
                for group in ordered_groups
                if self._group_sort_key(group[0], group[1])
                < self._group_sort_key(boundary[0], boundary[1])
            ][::-1]

        selected_groups = []
        selected_count = 0
        for group in eligible_groups:
            if selected_groups and selected_count >= request.target_size:
                break
            selected_groups.append(group)
            selected_count += group[3]
        if direction == "previous":
            selected_groups.reverse()

        selected_keys = {
            (shape_id, environment_text)
            for shape_id, environment_text, _, _ in selected_groups
        }
        row_query = self._filtered_execution_query(
            run_id=request.run_id,
            user_id=request.user_id,
            filters=filters,
        )
        if selected_keys:
            row_query = row_query.filter(
                or_(
                    *[
                        and_(
                            TestCaseVersions.environment_shape_id
                            == shape_id
                            if shape_id is not None
                            else TestCaseVersions.environment_shape_id.is_(None),
                            group_environment == environment_text,
                        )
                        for shape_id, environment_text in selected_keys
                    ]
                )
            )
            row_query = row_query.order_by(
                TestCaseVersions.environment_shape_id.nullsfirst(),
                group_environment,
                func.lower(TestCaseVersions.name),
                Executions.id,
            )
            execution_responses = [
                self._compact_response(row)
                for row in row_query.all()
            ]
        else:
            execution_responses = []

        if not selected_groups:
            return self._execution_page_response(
                request,
                execution_responses,
                None,
                None,
                False,
                False,
            )

        first_group = selected_groups[0]
        last_group = selected_groups[-1]
        first_key = self._group_sort_key(first_group[0], first_group[1])
        last_key = self._group_sort_key(last_group[0], last_group[1])
        has_previous = any(
            self._group_sort_key(group[0], group[1]) < first_key
            for group in ordered_groups
        )
        has_next = any(
            self._group_sort_key(group[0], group[1]) > last_key
            for group in ordered_groups
        )
        previous_cursor = (
            self._encode_cursor(
                request.run_id,
                fingerprint,
                "previous",
                first_group[0],
                first_group[1],
            )
            if has_previous
            else None
        )
        next_cursor = (
            self._encode_cursor(
                request.run_id,
                fingerprint,
                "next",
                last_group[0],
                last_group[1],
            )
            if has_next
            else None
        )
        return self._execution_page_response(
            request,
            execution_responses,
            next_cursor,
            previous_cursor,
            has_next,
            has_previous,
        )

    def refresh_execution_rows(
        self,
        request: ExecutionRefreshServiceRequest,
    ) -> ExecutionRefreshResponse:
        self._require_readable_run(request.run_id, request.user_id)
        rows = (
            self._compact_execution_query(request.run_id, request.user_id)
            .filter(Executions.id.in_(request.revisions))
            .all()
        )
        visible_ids = {row[0].id for row in rows}
        changed_rows = [
            self._compact_response(row)
            for row in rows
            if row[1].revision_number != request.revisions[row[0].id]
        ]
        return ExecutionRefreshResponse(
            visible_execution_ids=sorted(visible_ids),
            executions=changed_rows,
        )

    def execution_ids_for_export(self, run_id: int, user_id: int) -> list[int]:
        self._require_readable_run(run_id, user_id)
        rows = (
            self.db.query(Executions.id)
            .filter(Executions.run_id == run_id)
            .order_by(Executions.id)
            .all()
        )
        return [execution_id for (execution_id,) in rows]

    def _require_readable_run(self, run_id: int, user_id: int) -> Runs:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Run does not exist or is not accessible."
            )
        return run

    def _compact_execution_query(self, run_id: int, user_id: int):
        latest_revision_number = (
            self.db.query(func.max(ExecutionRevisions.revision_number))
            .filter(ExecutionRevisions.execution_id == Executions.id)
            .correlate(Executions)
            .scalar_subquery()
        )
        return (
            self.db.query(
                Executions,
                ExecutionRevisions,
                TestCaseVersions.id,
                TestCaseVersions.test_case_id,
                TestCaseVersions.name,
                Categories.id,
                Categories.name,
                TestSuites.id,
                TestSuites.name,
                TestCaseVersions.environment_shape_id,
                EnvironmentShapes.environment_shape,
                Users.first_name,
                Users.last_name,
                Users.email,
            )
            .join(Runs, Runs.id == Executions.run_id)
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .join(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .outerjoin(
                EnvironmentShapes,
                EnvironmentShapes.id == TestCaseVersions.environment_shape_id,
            )
            .join(
                ExecutionRevisions,
                and_(
                    ExecutionRevisions.execution_id == Executions.id,
                    ExecutionRevisions.revision_number == latest_revision_number,
                ),
            )
            .outerjoin(Users, Users.id == ExecutionRevisions.assigned_to)
            .filter(
                Executions.run_id == run_id,
                Runs.project_id.in_(
                    self.project_permission_queries.projects_with_permission(
                        user_id=user_id,
                        permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
                    )
                ),
            )
        )

    def _filtered_execution_query(
        self,
        run_id: int,
        user_id: int,
        filters: ExecutionPageFilters,
    ):
        query = self._compact_execution_query(run_id, user_id)
        if filters.suite_ids is not None:
            query = (
                query.filter(TestSuites.id.in_(filters.suite_ids))
                if filters.suite_ids
                else query.filter(false())
            )
        if filters.category_ids is not None:
            query = (
                query.filter(Categories.id.in_(filters.category_ids))
                if filters.category_ids
                else query.filter(false())
            )
        if filters.environment_group_ids is not None:
            if not filters.environment_group_ids:
                query = query.filter(false())
            else:
                group_terms = []
                for shape_id, environment in self._resolve_environment_groups(
                    run_id,
                    user_id,
                    filters.environment_group_ids,
                ):
                    group_terms.append(
                        and_(
                            TestCaseVersions.environment_shape_id == shape_id
                            if shape_id is not None
                            else TestCaseVersions.environment_shape_id.is_(None),
                            ExecutionRevisions.environment.is_(None)
                            if environment is None
                            else ExecutionRevisions.environment == environment,
                        )
                    )
                query = query.filter(
                    or_(*group_terms) if group_terms else false()
                )
        if filters.assignee_ids is not None or filters.include_unassigned:
            assignee_terms = []
            if filters.assignee_ids:
                assignee_terms.append(
                    ExecutionRevisions.assigned_to.in_(filters.assignee_ids)
                )
            if filters.include_unassigned:
                assignee_terms.append(ExecutionRevisions.assigned_to.is_(None))
            query = query.filter(or_(*assignee_terms) if assignee_terms else false())
        if filters.test_case_search.strip():
            literal_search = (
                filters.test_case_search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            query = query.filter(
                TestCaseVersions.name.ilike(
                    f"%{literal_search}%",
                    escape="\\",
                )
            )
        execution_state = filters.execution_state
        if execution_state is None:
            if filters.only_running_or_ready:
                execution_state = "running_or_ready"
            elif filters.hide_completed:
                execution_state = "not_done"
            else:
                execution_state = "all"
        if execution_state == "done":
            query = query.filter(ExecutionRevisions.completed_at.is_not(None))
        elif execution_state == "not_done":
            query = query.filter(ExecutionRevisions.completed_at.is_(None))
        elif execution_state in {"ready", "running", "running_or_ready"}:
            run = self._require_readable_run(run_id, user_id)
            if run.started_at is None or run.done_at is not None:
                query = query.filter(false())
            elif execution_state == "running":
                query = query.filter(ExecutionRevisions.running.is_(True))
            elif execution_state == "ready":
                query = query.filter(
                    and_(
                        ExecutionRevisions.running.is_(False),
                        ExecutionRevisions.valid.is_(True),
                        ExecutionRevisions.started_at.is_(None),
                        ExecutionRevisions.completed_at.is_(None),
                        ExecutionRevisions.assigned_to == user_id,
                    )
                )
            else:
                query = query.filter(
                    and_(
                        ExecutionRevisions.completed_at.is_(None),
                        or_(
                            ExecutionRevisions.running.is_(True),
                            and_(
                                ExecutionRevisions.valid.is_(True),
                                ExecutionRevisions.started_at.is_(None),
                                ExecutionRevisions.assigned_to == user_id,
                            ),
                        ),
                    )
                )
        return query

    @staticmethod
    def _user_label(row) -> str:
        name = " ".join(
            value for value in (row[11], row[12]) if value
        )
        if row[1].assigned_to is None:
            return "UNASSIGNED"
        return name or row[13] or f"USER {row[1].assigned_to}"

    @staticmethod
    def _compact_response(row) -> CompactExecutionResponse:
        execution, revision = row[0], row[1]
        version = RunService._row_version_data(row)
        first_name, last_name, email = row[11:14]
        return CompactExecutionResponse(
            id=execution.id,
            run_id=execution.run_id,
            test_case_version_id=execution.test_case_version_id,
            environment_group_id=RunService._environment_group_id(
                version["environment_shape_id"],
                revision.environment,
            ),
            test_suite_name=version["suite_name"],
            environment=revision.environment,
            assigned_to=revision.assigned_to,
            assigned_to_first_name=first_name,
            assigned_to_last_name=last_name,
            assigned_to_email=email,
            valid=revision.valid,
            started_at=revision.started_at,
            completed_at=revision.completed_at,
            running=revision.running,
            state=revision.state,
            revision_number=revision.revision_number,
            test_case_version=CompactExecutionTestCaseVersion(
                id=version["test_case_version_id"],
                test_case_id=version["test_case_id"],
                name=version["name"],
                suite_id=version["suite_id"],
                category_id=version["category_id"],
                category_name=version["category_name"],
                test_suite_name=version["suite_name"],
                environment_shape_id=version["environment_shape_id"],
                environment_shape=version["environment_shape"],
            ),
        )

    @staticmethod
    def _row_version_data(row) -> dict[str, Any]:
        return {
            "test_case_version_id": row[2],
            "test_case_id": row[3],
            "name": row[4],
            "category_id": row[5],
            "category_name": row[6],
            "suite_id": row[7],
            "suite_name": row[8],
            "environment_shape_id": row[9],
            "environment_shape": row[10],
        }

    @staticmethod
    def _canonical_json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"))

    @classmethod
    def _environment_group_id(
        cls,
        shape_id: int | None,
        environment: dict[str, Any] | None,
    ) -> str:
        canonical = cls._canonical_json(
            {"shape_id": shape_id, "environment": environment}
        )
        return hashlib.sha256(canonical.encode()).hexdigest()

    def _resolve_environment_groups(
        self,
        run_id: int,
        user_id: int,
        group_ids: list[str],
    ) -> list[tuple[int | None, dict[str, Any] | None]]:
        options = (
            self._compact_execution_query(run_id, user_id)
            .with_entities(
                TestCaseVersions.environment_shape_id,
                ExecutionRevisions.environment,
            )
            .distinct()
            .all()
        )
        requested = set(group_ids)
        return [
            (shape_id, environment)
            for shape_id, environment in options
            if self._environment_group_id(shape_id, environment) in requested
        ]

    @staticmethod
    def _environment_label(environment: dict[str, Any] | None) -> str:
        if not environment:
            return "NO ENVIRONMENT"
        return " · ".join(
            f"{name}: {value if isinstance(value, str) else json.dumps(value, sort_keys=True)}"
            for name, value in sorted(environment.items())
        )

    @staticmethod
    def _group_sort_key(shape_id, environment_text):
        return (
            shape_id is not None,
            shape_id or 0,
            environment_text or "",
        )

    @classmethod
    def _filter_fingerprint(cls, filters: dict[str, Any]) -> str:
        return hashlib.sha256(cls._canonical_json(filters).encode()).hexdigest()

    def _encode_cursor(
        self,
        run_id: int,
        fingerprint: str,
        direction: str,
        shape_id: int | None,
        environment_text: str,
    ) -> str:
        payload = self._canonical_json(
            {
                "version": 1,
                "run_id": run_id,
                "filters": fingerprint,
                "direction": direction,
                "shape_id": shape_id,
                "environment_text": environment_text,
            }
        ).encode()
        return base64.urlsafe_b64encode(payload).decode().rstrip("=")

    @staticmethod
    def _decode_cursor(cursor: str) -> dict[str, Any]:
        try:
            encoded = cursor + "=" * (-len(cursor) % 4)
            payload = json.loads(base64.urlsafe_b64decode(encoded))
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("run_id"), int)
                or payload.get("shape_id") is not None
                and (
                    not isinstance(payload.get("shape_id"), int)
                    or payload["shape_id"] <= 0
                )
                or payload.get("environment_text") is not None
                and not isinstance(payload.get("environment_text"), str)
                or not isinstance(payload.get("filters"), str)
            ):
                raise ValueError
            return payload
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid execution page cursor.") from exc

    @staticmethod
    def _execution_page_response(
        request,
        executions,
        next_cursor,
        previous_cursor,
        has_next,
        has_previous,
    ) -> ExecutionPageResponse:
        return ExecutionPageResponse(
            run_id=request.run_id,
            executions=executions,
            next_cursor=next_cursor,
            previous_cursor=previous_cursor,
            has_next=has_next,
            has_previous=has_previous,
        )

    def start(self, request: RunStartServiceRequest) -> RunResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
        )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ValueError("Run does not exist or is not accessible.")
        if run.started_at is not None:
            raise ValueError("Run has already been started.")
        if run.done_at is not None:
            raise ValueError("A closed run cannot be started.")

        run.started_at = datetime.now(timezone.utc)
        run.started_by = request.user_id

        try:
            self.db.flush()
            response = RunResponse(
                id=run.id,
                name=run.name,
                project_id=run.project_id,
                created_at=run.created_at,
                created_by=run.created_by,
                started_at=run.started_at,
                started_by=run.started_by,
                done_at=run.done_at,
                done_by=run.done_by,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return response

    def done(self, request: RunDoneServiceRequest) -> RunDoneResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
        )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ValueError("Run does not exist or is not accessible.")
        if run.started_at is None:
            raise ValueError("A run must be started before it can be closed.")
        if run.done_at is not None:
            raise ValueError("Run is already closed.")

        done_at = datetime.now(timezone.utc)
        if done_at <= run.started_at:
            raise ValueError("Run completion time must be after its start time.")

        try:
            execution_ids = (
                self.db.query(Executions.id)
                .filter(Executions.run_id == run.id)
                .order_by(Executions.id)
                .with_for_update()
                .all()
            )
            latest_revision_number = (
                self.db.query(func.max(ExecutionRevisions.revision_number))
                .filter(ExecutionRevisions.execution_id == Executions.id)
                .correlate(Executions)
                .scalar_subquery()
            )
            latest_revisions = (
                self.db.query(Executions, ExecutionRevisions)
                .join(
                    ExecutionRevisions,
                    and_(
                        ExecutionRevisions.execution_id == Executions.id,
                        ExecutionRevisions.revision_number
                        == latest_revision_number,
                    ),
                )
                .filter(Executions.run_id == run.id)
                .order_by(Executions.id)
                .with_for_update()
                .all()
            )
            if len(latest_revisions) != len(execution_ids):
                raise RuntimeError(
                    f"Run {run.id} contains one or more executions without revisions."
                )
            for execution, current in latest_revisions:
                if not current.running:
                    continue
                state_fields = (
                    "assigned_to",
                    "started_at",
                    "started_by",
                    "completed_at",
                    "completed_by",
                    "running",
                    "state",
                    "status_id",
                    "actual_result",
                    "environment",
                    "valid",
                )
                revision_state: dict[str, Any] = {}
                for field in state_fields:
                    if field == "running":
                        revision_state[field] = False
                    elif field == "state":
                        revision_state[field] = ExecutionState.RUN_CLOSED
                    else:
                        revision_state[field] = deepcopy(
                            getattr(current, field)
                        )
                execution.timeline_sequence += 1
                self.db.add(
                    ExecutionRevisions(
                        execution_id=execution.id,
                        revision_number=current.revision_number + 1,
                        timeline_sequence=execution.timeline_sequence,
                        action="run_closed",
                        created_at=done_at,
                        created_by=request.user_id,
                        **revision_state,
                    )
                )
            run.done_at = done_at
            run.done_by = request.user_id
            response = RunDoneResponse(
                name=run.name,
                started_at=run.started_at,
                done_at=run.done_at,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return response
