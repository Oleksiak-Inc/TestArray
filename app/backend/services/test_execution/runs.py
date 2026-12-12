from copy import deepcopy
import base64
from datetime import datetime, timezone
import hashlib
import json
from time import perf_counter
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from sqlalchemy import String, and_, case, cast, false, func, or_, select, true
from sqlalchemy.dialects.postgresql import JSONB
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
from app.database.model.projects.projects import Projects
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_roles import ProjectRoles
from app.database.model.projects.project_role_permissions import ProjectRolePermissions
from app.database.model.projects.project_permissions import ProjectPermissions


class RunService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def _run_permission_exists(self, user_id: int, permission: ProjectPermission):
        return (
            select(true())
            .select_from(ProjectMembers)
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
                ProjectMembers.project_id == Runs.project_id,
                ProjectMembers.user_id == user_id,
                ProjectPermissions.code == permission.code,
            )
            .exists()
        )

    @staticmethod
    def print_timing(operation: str, timings: dict[str, float]) -> None:
        details = " ".join(
            f"{name}_ms={elapsed_ms:.3f}"
            for name, elapsed_ms in timings.items()
        )
        print(f"[PERF] {operation} {details}", flush=True)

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
        validators_by_shape_id: dict[int, Draft202012Validator] = {}
        validated_shape_environment_pairs: set[tuple[int, int]] = set()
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
                        validation_pair = (shape.id, environment_index)
                        if (
                            validation_pair
                            not in validated_shape_environment_pairs
                        ):
                            if shape.id not in validators_by_shape_id:
                                validators_by_shape_id[shape.id] = (
                                    Draft202012Validator(shape.environment_shape)
                                )
                            try:
                                validators_by_shape_id[shape.id].validate(environment)
                            except JsonSchemaValidationError as exc:
                                raise ValueError(
                                    "Invalid environment data for test-case version "
                                    f"{version.id}: {exc.message}"
                                ) from exc
                            validated_shape_environment_pairs.add(validation_pair)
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
                    timeline_sequence=1,
                )
                for execution_data_item in execution_data
            ]

            self.db.add_all(executions)
            self.db.flush()

            revisions = []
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
                        state[field] = execution_data_item.environment
                    elif field == "running":
                        state[field] = False
                    elif field == "state":
                        state[field] = ExecutionState.NOT_STARTED
                    else:
                        state[field] = None if field != "valid" else True
                revision_number = 1
                revision = ExecutionRevisions(
                    execution_id=execution.id,
                    revision_number=revision_number,
                    timeline_sequence=1,
                    action="created",
                    created_at=datetime.now(timezone.utc),
                    created_by=request.user_id,
                    **state,
                )
                revisions.append(revision)

            self.db.add_all(revisions)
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
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                self._run_permission_exists(
                    request.user_id,
                    ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
                ),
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
        validators_by_shape_id: dict[int, Draft202012Validator] = {}
        validated_shape_environment_pairs: set[tuple[int, int]] = set()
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
                        validation_pair = (shape.id, environment_index)
                        if (
                            validation_pair
                            not in validated_shape_environment_pairs
                        ):
                            if shape.id not in validators_by_shape_id:
                                validators_by_shape_id[shape.id] = (
                                    Draft202012Validator(shape.environment_shape)
                                )
                            try:
                                validators_by_shape_id[shape.id].validate(environment)
                            except JsonSchemaValidationError as exc:
                                raise ValueError(
                                    "Invalid environment data for test-case version "
                                    f"{version.id}: {exc.message}"
                                ) from exc
                            validated_shape_environment_pairs.add(validation_pair)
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
                    timeline_sequence=1,
                )
                for execution_data_item in execution_data
            ]

            self.db.add_all(executions)
            self.db.flush()

            revisions = []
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
                        state[field] = execution_data_item.environment
                    elif field == "running":
                        state[field] = False
                    elif field == "state":
                        state[field] = ExecutionState.NOT_STARTED
                    else:
                        state[field] = None if field != "valid" else True
                revision_number = 1
                revision = ExecutionRevisions(
                    execution_id=execution.id,
                    revision_number=revision_number,
                    timeline_sequence=1,
                    action="created",
                    created_at=datetime.now(timezone.utc),
                    created_by=request.user_id,
                    **state,
                )
                revisions.append(revision)

            self.db.add_all(revisions)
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
                    ExecutionRevisions.timeline_sequence
                    == Executions.timeline_sequence,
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
        timing_start = perf_counter()
        sql_build_start = timing_start
        base_rows = (
            self.db.query(
                Executions.id.label("execution_id"),
                ExecutionRevisions.completed_at.label("completed_at"),
                TestCaseVersions.environment_shape_id.label(
                    "environment_shape_id"
                ),
                EnvironmentShapes.environment_shape.label(
                    "environment_shape"
                ),
                ExecutionRevisions.environment.label("environment"),
                TestSuites.id.label("suite_id"),
                TestSuites.name.label("suite_name"),
                Categories.id.label("category_id"),
                Categories.name.label("category_name"),
                ExecutionRevisions.assigned_to.label("assigned_to"),
                Users.first_name.label("assignee_first_name"),
                Users.last_name.label("assignee_last_name"),
                Users.email.label("assignee_email"),
            )
            .select_from(Executions)
            .join(Runs, Runs.id == Executions.run_id)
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
                    ExecutionRevisions.timeline_sequence
                    == Executions.timeline_sequence,
                ),
            )
            .outerjoin(Users, Users.id == ExecutionRevisions.assigned_to)
            .filter(
                Executions.run_id == request.run_id,
                self._run_permission_exists(
                    request.user_id,
                    ProjectPermission.TEST_EXECUTION_READ_SCOPED,
                ),
            )
            .cte("execution_filter_base")
        )

        counts = (
            self.db.query(
                func.count(base_rows.c.execution_id).label("total_execution_count"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                base_rows.c.completed_at.is_not(None),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("completed_execution_count"),
            )
            .select_from(base_rows)
            .cte("execution_filter_counts")
        )

        environment_rows = (
            self.db.query(
                base_rows.c.environment_shape_id,
                base_rows.c.environment_shape,
                base_rows.c.environment,
                func.count(base_rows.c.execution_id).label("execution_count"),
            )
            .select_from(base_rows)
            .group_by(
                base_rows.c.environment_shape_id,
                base_rows.c.environment_shape,
                base_rows.c.environment,
            )
            .cte("execution_filter_environment_rows")
        )
        environment_payload = (
            self.db.query(
                func.coalesce(
                    func.jsonb_agg(
                        func.jsonb_build_object(
                            "shape_id",
                            environment_rows.c.environment_shape_id,
                            "environment_shape",
                            environment_rows.c.environment_shape,
                            "environment",
                            environment_rows.c.environment,
                            "execution_count",
                            environment_rows.c.execution_count,
                        )
                    ),
                    cast("[]", JSONB),
                ).label("rows")
            )
            .select_from(environment_rows)
            .cte("execution_filter_environment_payload")
        )

        suite_rows = (
            self.db.query(base_rows.c.suite_id, base_rows.c.suite_name)
            .select_from(base_rows)
            .distinct()
            .cte("execution_filter_suite_rows")
        )
        suite_payload = (
            self.db.query(
                func.coalesce(
                    func.jsonb_agg(
                        func.jsonb_build_object(
                            "id",
                            suite_rows.c.suite_id,
                            "name",
                            suite_rows.c.suite_name,
                        )
                    ),
                    cast("[]", JSONB),
                ).label("rows")
            )
            .select_from(suite_rows)
            .cte("execution_filter_suite_payload")
        )

        category_rows = (
            self.db.query(
                base_rows.c.category_id,
                base_rows.c.category_name,
                base_rows.c.suite_id,
            )
            .select_from(base_rows)
            .distinct()
            .cte("execution_filter_category_rows")
        )
        category_payload = (
            self.db.query(
                func.coalesce(
                    func.jsonb_agg(
                        func.jsonb_build_object(
                            "id",
                            category_rows.c.category_id,
                            "name",
                            category_rows.c.category_name,
                            "suite_id",
                            category_rows.c.suite_id,
                        )
                    ),
                    cast("[]", JSONB),
                ).label("rows")
            )
            .select_from(category_rows)
            .cte("execution_filter_category_payload")
        )

        assignee_rows = (
            self.db.query(
                base_rows.c.assigned_to,
                base_rows.c.assignee_first_name,
                base_rows.c.assignee_last_name,
                base_rows.c.assignee_email,
            )
            .select_from(base_rows)
            .distinct()
            .cte("execution_filter_assignee_rows")
        )
        assignee_payload = (
            self.db.query(
                func.coalesce(
                    func.jsonb_agg(
                        func.jsonb_build_object(
                            "id",
                            assignee_rows.c.assigned_to,
                            "first_name",
                            assignee_rows.c.assignee_first_name,
                            "last_name",
                            assignee_rows.c.assignee_last_name,
                            "email",
                            assignee_rows.c.assignee_email,
                        )
                    ),
                    cast("[]", JSONB),
                ).label("rows")
            )
            .select_from(assignee_rows)
            .cte("execution_filter_assignee_payload")
        )

        sql_build_end = perf_counter()
        result = (
            self.db.query(
                counts.c.total_execution_count,
                counts.c.completed_execution_count,
                environment_payload.c.rows,
                suite_payload.c.rows,
                category_payload.c.rows,
                assignee_payload.c.rows,
            )
            .select_from(
                counts,
                environment_payload,
                suite_payload,
                category_payload,
                assignee_payload,
            )
            .first()
        )
        sql_execute_end = perf_counter()
        python_start = sql_execute_end

        if result is None:
            total_execution_count = 0
            completed_count = 0
            environment_payload_rows = []
            suite_payload_rows = []
            category_payload_rows = []
            assignee_payload_rows = []
        else:
            (
                total_execution_count,
                completed_count,
                environment_payload_rows,
                suite_payload_rows,
                category_payload_rows,
                assignee_payload_rows,
            ) = result

        def json_rows(value):
            if value is None:
                return []
            if isinstance(value, str):
                return json.loads(value)
            return list(value)

        environment_payload_rows = json_rows(environment_payload_rows)
        suite_payload_rows = json_rows(suite_payload_rows)
        category_payload_rows = json_rows(category_payload_rows)
        assignee_payload_rows = json_rows(assignee_payload_rows)

        environment_rows = [
            (
                row["shape_id"],
                row["environment_shape"],
                row["environment"],
                int(row["execution_count"]),
            )
            for row in environment_payload_rows
        ]
        suite_rows = [
            (row["id"], row["name"])
            for row in suite_payload_rows
        ]
        category_rows = [
            (row["id"], row["name"], row["suite_id"])
            for row in category_payload_rows
        ]
        assignee_rows = [
            (
                row["id"],
                row["first_name"],
                row["last_name"],
                row["email"],
            )
            for row in assignee_payload_rows
        ]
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
        response = ExecutionFilterOptionsResponse(
            run_id=request.run_id,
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
        python_end = perf_counter()
        self.print_timing(
            "execution_filter_options",
            {
                "sql_build": (sql_build_end - sql_build_start) * 1000,
                "sql_execute": (sql_execute_end - sql_build_end) * 1000,
                "python_logic": (python_end - python_start) * 1000,
                "total": (python_end - timing_start) * 1000,
            },
        )
        return response

    def query_execution_page(
        self,
        request: ExecutionPageServiceRequest,
    ) -> ExecutionPageResponse:
        timing_start = perf_counter()
        filters = request.filters
        row_query, latest_revision = self._filtered_execution_query(
            run_id=request.run_id,
            user_id=request.user_id,
            filters=filters,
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
                or (
                    cursor.get("shape_id") is not None
                    and (
                        not isinstance(cursor["shape_id"], int)
                        or cursor["shape_id"] <= 0
                    )
                )
                or (
                    cursor.get("environment_text") is not None
                    and not isinstance(cursor["environment_text"], str)
                )
                or not isinstance(cursor.get("execution_id"), int)
                or cursor["execution_id"] <= 0
            ):
                raise ValueError("Invalid or stale execution page cursor.")
            direction = cursor["direction"]
            boundary = (
                cursor["shape_id"],
                cursor["environment_text"],
                cursor["execution_id"],
            )

        sql_build_end = perf_counter()
        if boundary is None:
            if direction != "next":
                raise ValueError("Invalid execution page cursor.")
        elif direction == "next":
            row_query = row_query.filter(
                self._environment_page_key_after(
                    boundary,
                    latest_revision,
                )
            )
        else:
            row_query = row_query.filter(
                self._environment_page_key_before(
                    boundary,
                    latest_revision,
                )
            )
            row_query = row_query.order_by(
                TestCaseVersions.environment_shape_id.desc().nullslast(),
                latest_revision.c.environment.desc().nullslast(),
                Executions.id.desc(),
            )
            rows = row_query.limit(request.target_size + 1).all()
            sql_execute_end = perf_counter()
            rows.reverse()
            has_previous = len(rows) > request.target_size
            if has_previous:
                rows = rows[1:]
            execution_responses = [self._compact_response(row) for row in rows]
            if not execution_responses:
                response = self._execution_page_response(
                    request,
                    execution_responses,
                    None,
                    None,
                    True,
                    False,
                )
                python_end = perf_counter()
                self.print_timing(
                    "execution_page",
                    {
                        "sql_build": (sql_build_end - timing_start) * 1000,
                        "sql_execute": (sql_execute_end - sql_build_end) * 1000,
                        "python_logic": (python_end - sql_execute_end) * 1000,
                        "total": (python_end - timing_start) * 1000,
                    },
                )
                return response
            has_next = True
        if direction == "next":
            row_query = row_query.order_by(
                TestCaseVersions.environment_shape_id.nullsfirst(),
                latest_revision.c.environment,
                Executions.id,
            )
            rows = row_query.limit(request.target_size + 1).all()
            sql_execute_end = perf_counter()
            has_next = len(rows) > request.target_size
            if has_next:
                rows = rows[:request.target_size]
            execution_responses = [self._compact_response(row) for row in rows]
            has_previous = boundary is not None

        if not execution_responses:
            response = self._execution_page_response(
                request,
                execution_responses,
                None,
                None,
                False,
                False,
            )
            python_end = perf_counter()
            self.print_timing(
                "execution_page",
                {
                    "sql_build": (sql_build_end - timing_start) * 1000,
                    "sql_execute": (sql_execute_end - sql_build_end) * 1000,
                    "python_logic": (python_end - sql_execute_end) * 1000,
                    "total": (python_end - timing_start) * 1000,
                },
            )
            return response

        first_row = execution_responses[0]
        last_row = execution_responses[-1]
        first_key = (
            first_row.test_case_version.environment_shape_id,
            (
                self._canonical_json(first_row.environment)
                if first_row.environment is not None
                else None
            ),
            first_row.id,
        )
        last_key = (
            last_row.test_case_version.environment_shape_id,
            (
                self._canonical_json(last_row.environment)
                if last_row.environment is not None
                else None
            ),
            last_row.id,
        )
        previous_cursor = (
            self._encode_cursor(
                request.run_id,
                fingerprint,
                "previous",
                first_key,
            )
            if has_previous
            else None
        )
        next_cursor = (
            self._encode_cursor(
                request.run_id,
                fingerprint,
                "next",
                last_key,
            )
            if has_next
            else None
        )
        response = self._execution_page_response(
            request,
            execution_responses,
            next_cursor,
            previous_cursor,
            has_next,
            has_previous,
        )
        python_end = perf_counter()
        self.print_timing(
            "execution_page",
            {
                "sql_build": (sql_build_end - timing_start) * 1000,
                "sql_execute": (sql_execute_end - sql_build_end) * 1000,
                "python_logic": (python_end - sql_execute_end) * 1000,
                "total": (python_end - timing_start) * 1000,
            },
        )
        return response

    def refresh_execution_rows(
        self,
        request: ExecutionRefreshServiceRequest,
    ) -> ExecutionRefreshResponse:
        timing_start = perf_counter()
        sql_query, _latest_revision = self._compact_execution_query(
            request.run_id,
            request.user_id,
        ).filter(Executions.id.in_(request.revisions))
        sql_build_end = perf_counter()
        rows = sql_query.all()
        sql_execute_end = perf_counter()
        visible_ids = {row[0].id for row in rows}
        changed_rows = [
            self._compact_response(row)
            for row in rows
            if row[18] != request.revisions[row[0]]
        ]
        response = ExecutionRefreshResponse(
            visible_execution_ids=sorted(visible_ids),
            executions=changed_rows,
        )
        python_end = perf_counter()
        self.print_timing(
            "execution_refresh",
            {
                "sql_build": (sql_build_end - timing_start) * 1000,
                "sql_execute": (sql_execute_end - sql_build_end) * 1000,
                "python_logic": (python_end - sql_execute_end) * 1000,
                "total": (python_end - timing_start) * 1000,
            },
        )
        return response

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
        execution_permission_exists = (
            self.db.query(true())
            .select_from(ProjectMembers)
            .join(
                ProjectRoles,
                ProjectRoles.id == ProjectMembers.role_id,
            )
            .join(
                ProjectRolePermissions,
                ProjectRolePermissions.role_id == ProjectRoles.id,
            )
            .join(
                ProjectPermissions,
                ProjectPermissions.id == ProjectRolePermissions.permission_id,
            )
            .filter(
                ProjectMembers.project_id == Runs.project_id,
                ProjectMembers.user_id == user_id,
                ProjectPermissions.code
                == ProjectPermission.TEST_EXECUTION_READ_SCOPED.code,
            )
            .exists()
        )
        latest_revision = (
            select(
                ExecutionRevisions.assigned_to.label("assigned_to"),
                ExecutionRevisions.started_at.label("started_at"),
                ExecutionRevisions.completed_at.label("completed_at"),
                ExecutionRevisions.running.label("running"),
                ExecutionRevisions.state.label("state"),
                ExecutionRevisions.valid.label("valid"),
                ExecutionRevisions.environment.label("environment"),
                ExecutionRevisions.revision_number.label("revision_number"),
            )
            .where(
                ExecutionRevisions.execution_id == Executions.id,
                ExecutionRevisions.timeline_sequence
                == Executions.timeline_sequence,
            )
            .limit(1)
            .lateral("latest_revision")
        )
        query = (
            self.db.query(
                Executions.id,
                Executions.run_id,
                Executions.test_case_version_id,
                TestCaseVersions.id,
                TestCaseVersions.test_case_id,
                TestCaseVersions.name,
                Categories.id,
                Categories.name,
                TestSuites.id,
                TestSuites.name,
                TestCaseVersions.environment_shape_id,
                latest_revision.c.assigned_to,
                latest_revision.c.started_at,
                latest_revision.c.completed_at,
                latest_revision.c.running,
                latest_revision.c.state,
                latest_revision.c.valid,
                latest_revision.c.environment,
                latest_revision.c.revision_number,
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
            .join(latest_revision, true())
            .outerjoin(Users, Users.id == latest_revision.c.assigned_to)
            .filter(
                Executions.run_id == run_id,
                execution_permission_exists,
            )
        )
        return query, latest_revision

    def _filtered_execution_query(
        self,
        run_id: int,
        user_id: int,
        filters: ExecutionPageFilters,
    ):
        query, latest_revision = self._compact_execution_query(
            run_id,
            user_id,
        )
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
                for shape_id, environment in (
                    self._decode_environment_group_ids(
                        filters.environment_group_ids
                    )
                ):
                    group_terms.append(
                        and_(
                            TestCaseVersions.environment_shape_id == shape_id
                            if shape_id is not None
                            else TestCaseVersions.environment_shape_id.is_(None),
                            latest_revision.c.environment.is_(None)
                            if environment is None
                            else latest_revision.c.environment == environment,
                        )
                    )
                query = query.filter(
                    or_(*group_terms) if group_terms else false()
                )
        if filters.assignee_ids is not None or filters.include_unassigned:
            assignee_terms = []
            if filters.assignee_ids:
                assignee_terms.append(
                    latest_revision.c.assigned_to.in_(filters.assignee_ids)
                )
            if filters.include_unassigned:
                assignee_terms.append(
                    latest_revision.c.assigned_to.is_(None)
                )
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
            query = query.filter(latest_revision.c.completed_at.is_not(None))
        elif execution_state == "not_done":
            query = query.filter(latest_revision.c.completed_at.is_(None))
        elif execution_state in {"ready", "running", "running_or_ready"}:
            query = query.filter(
                Runs.started_at.is_not(None),
                Runs.done_at.is_(None),
            )
            if execution_state == "running":
                query = query.filter(latest_revision.c.running.is_(True))
            elif execution_state == "ready":
                query = query.filter(
                    and_(
                        latest_revision.c.running.is_(False),
                        latest_revision.c.valid.is_(True),
                        latest_revision.c.started_at.is_(None),
                        latest_revision.c.completed_at.is_(None),
                        latest_revision.c.assigned_to == user_id,
                    )
                )
            else:
                query = query.filter(
                    and_(
                        latest_revision.c.completed_at.is_(None),
                        or_(
                            latest_revision.c.running.is_(True),
                            and_(
                                latest_revision.c.valid.is_(True),
                                latest_revision.c.started_at.is_(None),
                                latest_revision.c.assigned_to == user_id,
                            ),
                        ),
                    )
                )
        return query, latest_revision

    @staticmethod
    def _user_label(row) -> str:
        name = " ".join(
            value for value in (row[19], row[20]) if value
        )
        if row[11] is None:
            return "UNASSIGNED"
        return name or row[21] or f"USER {row[11]}"

    @staticmethod
    def _compact_response(row) -> CompactExecutionResponse:
        version = RunService._row_version_data(row)
        return CompactExecutionResponse(
            id=row[0],
            run_id=row[1],
            test_case_version_id=row[2],
            environment_group_id=RunService._environment_group_id(
                version["environment_shape_id"],
                row[17],
            ),
            test_suite_name=version["suite_name"],
            environment=row[17],
            assigned_to=row[11],
            assigned_to_first_name=row[19],
            assigned_to_last_name=row[20],
            assigned_to_email=row[21],
            valid=row[16],
            started_at=row[12],
            completed_at=row[13],
            running=row[14],
            state=row[15],
            revision_number=row[18],
            test_case_version=CompactExecutionTestCaseVersion(
                id=version["test_case_version_id"],
                test_case_id=version["test_case_id"],
                name=version["name"],
                suite_id=version["suite_id"],
                category_id=version["category_id"],
                category_name=version["category_name"],
                test_suite_name=version["suite_name"],
                environment_shape_id=version["environment_shape_id"],
            ),
        )

    @staticmethod
    def _row_version_data(row) -> dict[str, Any]:
        return {
            "test_case_version_id": row[3],
            "test_case_id": row[4],
            "name": row[5],
            "category_id": row[6],
            "category_name": row[7],
            "suite_id": row[8],
            "suite_name": row[9],
            "environment_shape_id": row[10],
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
        payload = cls._canonical_json(
            {
                "shape_id": shape_id,
                "environment": environment,
            }
        ).encode()
        encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        return f"eg1.{encoded}"

    @classmethod
    def _decode_environment_group_ids(
        cls,
        group_ids: list[str],
    ) -> list[tuple[int | None, dict[str, Any] | None]]:
        resolved = []
        for group_id in group_ids:
            if not group_id.startswith("eg1.") or len(group_id) <= 4:
                raise ValueError("Invalid environment group ID.")
            try:
                encoded = group_id[4:]
                encoded += "=" * (-len(encoded) % 4)
                payload = json.loads(base64.urlsafe_b64decode(encoded))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                raise ValueError("Invalid environment group ID.") from exc
            if not isinstance(payload, dict) or set(payload) != {
                "shape_id",
                "environment",
            }:
                raise ValueError("Invalid environment group ID.")
            shape_id = payload["shape_id"]
            environment = payload["environment"]
            if (
                shape_id is not None
                and (
                    not isinstance(shape_id, int)
                    or isinstance(shape_id, bool)
                    or shape_id <= 0
                )
            ):
                raise ValueError("Invalid environment group ID.")
            if environment is not None and not isinstance(environment, dict):
                raise ValueError("Invalid environment group ID.")
            resolved.append((shape_id, environment))
        return resolved

    @staticmethod
    def _environment_label(environment: dict[str, Any] | None) -> str:
        if not environment:
            return "NO ENVIRONMENT"
        return " · ".join(
            f"{name}: {value if isinstance(value, str) else json.dumps(value, sort_keys=True)}"
            for name, value in sorted(environment.items())
        )

    @classmethod
    def _filter_fingerprint(cls, filters: dict[str, Any]) -> str:
        return hashlib.sha256(cls._canonical_json(filters).encode()).hexdigest()

    @staticmethod
    def _group_sort_key(shape_id: int | None, environment_text: str | None):
        return (
            shape_id is not None,
            shape_id or 0,
            environment_text or "",
        )

    @staticmethod
    def _shape_equal(shape_id: int | None):
        if shape_id is None:
            return TestCaseVersions.environment_shape_id.is_(None)
        return TestCaseVersions.environment_shape_id == shape_id

    @staticmethod
    def _decode_environment_boundary(environment_text: str | None):
        if environment_text is None:
            return None
        try:
            return json.loads(environment_text)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid execution page cursor.") from exc

    @classmethod
    def _environment_page_key_after(
        cls,
        boundary: tuple[int | None, str | None, int],
        latest_revision,
    ):
        shape_id, environment_text, execution_id = boundary
        environment = latest_revision.c.environment
        if shape_id is None:
            shape_after = TestCaseVersions.environment_shape_id.is_not(None)
            same_shape = cls._shape_equal(None)
        else:
            shape_after = TestCaseVersions.environment_shape_id > shape_id
            same_shape = cls._shape_equal(shape_id)
        if environment_text is None:
            environment_after = environment.is_not(None)
        else:
            environment_boundary = cls._decode_environment_boundary(environment_text)
            environment_after = environment > environment_boundary
        same_environment_after = (
            environment.is_(None)
            if environment_text is None
            else environment == cls._decode_environment_boundary(environment_text)
        )
        return or_(
            shape_after,
            and_(
                same_shape,
                or_(
                    environment_after,
                    and_(
                        same_environment_after,
                        Executions.id > execution_id,
                    ),
                ),
            ),
        )

    @classmethod
    def _environment_page_key_before(
        cls,
        boundary: tuple[int | None, str | None, int],
        latest_revision,
    ):
        shape_id, environment_text, execution_id = boundary
        environment = latest_revision.c.environment
        if shape_id is None:
            shape_before = false()
        else:
            shape_before = or_(
                TestCaseVersions.environment_shape_id.is_(None),
                TestCaseVersions.environment_shape_id < shape_id,
            )
        same_shape = cls._shape_equal(shape_id)
        if environment_text is None:
            environment_before = false()
        else:
            environment_boundary = cls._decode_environment_boundary(environment_text)
            environment_before = or_(
                environment.is_(None),
                environment < environment_boundary,
            )
        same_environment_before = (
            environment.is_(None)
            if environment_text is None
            else environment == cls._decode_environment_boundary(environment_text)
        )
        return or_(
            shape_before,
            and_(
                same_shape,
                or_(
                    environment_before,
                    and_(
                        same_environment_before,
                        Executions.id < execution_id,
                    ),
                ),
            ),
        )

    def _encode_cursor(
        self,
        run_id: int,
        fingerprint: str,
        direction: str,
        boundary: tuple[int | None, str | None, int],
    ) -> str:
        shape_id, environment_text, execution_id = boundary
        payload = self._canonical_json(
            {
                "version": 1,
                "run_id": run_id,
                "filters": fingerprint,
                "direction": direction,
                "shape_id": shape_id,
                "environment_text": environment_text,
                "execution_id": execution_id,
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
                or (
                    payload.get("shape_id") is not None
                    and (
                        not isinstance(payload["shape_id"], int)
                        or payload["shape_id"] <= 0
                    )
                )
                or (
                    payload.get("environment_text") is not None
                    and not isinstance(payload["environment_text"], str)
                )
                or not isinstance(payload.get("execution_id"), int)
                or payload["execution_id"] <= 0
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
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                self._run_permission_exists(
                    request.user_id,
                    ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
                ),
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
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == request.run_id,
                self._run_permission_exists(
                    request.user_id,
                    ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
                ),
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
            latest_revisions = (
                self.db.query(Executions, ExecutionRevisions)
                .join(
                    ExecutionRevisions,
                    and_(
                        ExecutionRevisions.execution_id == Executions.id,
                        ExecutionRevisions.timeline_sequence
                        == Executions.timeline_sequence,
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
            closing_revisions = []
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
                closing_revisions.append(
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
            self.db.add_all(closing_revisions)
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
