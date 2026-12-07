from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from sqlalchemy import and_, func, or_, true
from sqlalchemy.orm import Session, aliased, joinedload

from app.backend.library.execution_states import ExecutionState
from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_catalog.statuses import StatusResponse
from app.backend.schemas.test_execution.runs import (
    ExecutionReadResponse,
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

    def query(
        self,
        request: RunQueryServiceRequest,
    ) -> list[RunResponse]:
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
            visible_test_case_versions_query(
                self.db,
                self.project_permission_queries,
                request.user_id,
            )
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
                executions=executions_by_run_id[run.id],
            )
            for run in runs
        ]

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
                .outerjoin(
                    assignee,
                    assignee.id == ExecutionRevisions.assigned_to,
                )
                .filter(Executions.run_id == run.id)
                .order_by(Executions.id)
                .all()
            )
            version_ids = {
                version.id
                for _, version, _, _, _, _, _ in execution_rows
            }
            visible_versions = (
                visible_test_case_versions_query(
                    self.db,
                    self.project_permission_queries,
                    request.user_id,
                )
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

            executions = []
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
                version_response = None
                if visible_version is not None:
                    version_response = RunTestCaseVersionResponse(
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
                        statuses=statuses_by_set_id[
                            visible_version.status_set_id
                        ],
                    )
                executions.append(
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
                executions=executions,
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
