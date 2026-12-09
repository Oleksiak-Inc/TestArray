from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import aiofiles
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from sqlalchemy import and_, func, or_
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session, aliased, joinedload

from app.backend.library.execution_states import ExecutionState
from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_catalog.statuses import StatusResponse
from app.backend.schemas.test_execution.runs import (
    ExecutionAssignmentResponse,
    ExecutionAssignmentServiceRequest,
    ExecutionCompleteResponse,
    ExecutionCompleteServiceRequest,
    ExecutionAttachmentDownloadResponse,
    ExecutionAttachmentDownloadServiceRequest,
    ExecutionAttachmentResponse,
    ExecutionAttachmentUploadServiceRequest,
    ExecutionAttachmentsQueryServiceRequest,
    ExecutionGetResponse,
    ExecutionGetManyServiceRequest,
    ExecutionGetServiceRequest,
    ExecutionHistoryAttachmentResponse,
    ExecutionHistoryQueryServiceRequest,
    ExecutionHistoryResponse,
    ExecutionInvalidateResponse,
    ExecutionInvalidateServiceRequest,
    ExecutionPauseServiceRequest,
    ExecutionReference,
    ExecutionReferenceGroup,
    ExecutionResumeServiceRequest,
    ExecutionStartResponse,
    ExecutionStartServiceRequest,
    ExecutionStateTransitionResponse,
    ExecutionUpdateResponse,
    ExecutionUpdateServiceRequest,
    RunTestCaseVersionResponse,
)
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
    ProjectPermissionQueries,
)
from app.backend.services.test_catalog.visibility_queries import (
    visible_test_case_versions_query,
    visible_test_suite_filter,
)
from app.database.model.identity.users import Users
from app.database.model.test_execution.attachments import Attachments
from app.database.model.test_execution.execution_relationships import (
    ExecutionRelationships,
)
from app.database.model.test_execution.execution_relationship_types import (
    ExecutionRelationshipTypes,
)
from app.database.model.test_execution.executions import Executions
from app.database.model.test_execution.execution_revisions import (
    ExecutionRevisions,
)
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.test_execution.runs import Runs
from app.database.model.test_catalog.statuses import Statuses
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.environment_shapes import EnvironmentShapes
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites
from app.utils.config import settings


class AttachmentTooLargeError(ValueError):
    """Raised when an uploaded attachment exceeds the configured size."""


class ExecutionService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def get(
        self,
        request: ExecutionGetServiceRequest,
    ) -> list[ExecutionGetResponse]:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        creator = aliased(Users)
        starter = aliased(Users)
        assignee = aliased(Users)
        revision_creator = aliased(Users)
        latest_revision_number = (
            self.db.query(func.max(ExecutionRevisions.revision_number))
            .filter(ExecutionRevisions.execution_id == Executions.id)
            .correlate(Executions)
            .scalar_subquery()
        )
        execution_row = (
            self.db.query(
                Executions,
                TestCaseVersions,
                TestSuites.name,
                creator.email,
                ExecutionRevisions,
                revision_creator.email,
                starter.email,
                assignee.email,
            )
            .join(Runs, Runs.id == Executions.run_id)
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .join(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .join(creator, creator.id == Executions.created_by)
            .join(
                ExecutionRevisions,
                and_(
                    ExecutionRevisions.execution_id == Executions.id,
                    ExecutionRevisions.revision_number
                    == latest_revision_number,
                ),
            )
            .join(
                revision_creator,
                revision_creator.id == ExecutionRevisions.created_by,
            )
            .outerjoin(starter, starter.id == ExecutionRevisions.started_by)
            .outerjoin(assignee, assignee.id == ExecutionRevisions.assigned_to)
            .filter(
                Executions.id == request.execution_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .first()
        )
        if execution_row is None:
            return []

        (
            execution,
            version,
            test_suite_name,
            created_by_email,
            revision,
            revision_created_by_email,
            started_by_email,
            assigned_to_email,
        ) = execution_row
        visible_version = (
            self.db.query(TestCaseVersions)
            .filter(TestCaseVersions.id == version.id)
            .options(
                joinedload(TestCaseVersions.environment_shape),
                joinedload(TestCaseVersions.test_case)
                .joinedload(TestCases.category)
                .joinedload(Categories.test_suite),
            )
            .first()
        )
        possible_statuses: list[StatusResponse] = []
        if visible_version is not None:
            possible_statuses = [
                StatusResponse(
                    id=status.id,
                    name=status.name,
                    description=status.description,
                    background_color=status.background_color,
                    detail_color=status.detail_color,
                )
                for status in (
                    self.db.query(Statuses)
                    .filter(
                        Statuses.status_set_id
                        == visible_version.status_set_id
                    )
                    .order_by(Statuses.id)
                    .all()
                )
            ]

        attachments = [
            ExecutionAttachmentResponse(id=attachment_id, name=name)
            for attachment_id, name in (
                self.db.query(Attachments.id, Attachments.name)
                .filter(Attachments.execution_id == execution.id)
                .order_by(Attachments.id)
                .all()
            )
        ]
        attachment_ids = [attachment.id for attachment in attachments]
        source_execution = aliased(Executions)
        related_execution = aliased(Executions)
        source_run = aliased(Runs)
        related_run = aliased(Runs)
        reference_rows = (
            self.db.query(
                ExecutionRelationshipTypes.name,
                ExecutionRelationships.execution_id,
                ExecutionRelationships.related_execution_id,
            )
            .join(
                ExecutionRelationshipTypes,
                ExecutionRelationshipTypes.id
                == ExecutionRelationships.relation_type_id,
            )
            .join(
                source_execution,
                source_execution.id == ExecutionRelationships.execution_id,
            )
            .join(
                related_execution,
                related_execution.id
                == ExecutionRelationships.related_execution_id,
            )
            .join(source_run, source_run.id == source_execution.run_id)
            .join(related_run, related_run.id == related_execution.run_id)
            .filter(
                or_(
                    ExecutionRelationships.execution_id == execution.id,
                    ExecutionRelationships.related_execution_id
                    == execution.id,
                ),
                source_run.project_id.in_(accessible_project_ids),
                related_run.project_id.in_(accessible_project_ids),
            )
            .order_by(
                ExecutionRelationshipTypes.name,
                ExecutionRelationships.execution_id,
                ExecutionRelationships.related_execution_id,
            )
            .all()
        )
        references_by_type: dict[str, list[ExecutionReference]] = {}
        for reference_type, source_id, related_id in reference_rows:
            references_by_type.setdefault(reference_type, []).append(
                ExecutionReference(
                    execution_id=source_id,
                    related_execution_id=related_id,
                )
            )

        test_case_version = (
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
                statuses=possible_statuses,
            )
            if visible_version is not None
            else None
        )
        return [
            ExecutionGetResponse(
                id=execution.id,
                run_id=execution.run_id,
                test_case_version_id=execution.test_case_version_id,
                test_suite_name=test_suite_name,
                environment=revision.environment,
                created_by=execution.created_by,
                created_by_email=created_by_email,
                started_by=revision.started_by,
                started_by_email=started_by_email,
                assigned_to=revision.assigned_to,
                assigned_to_email=assigned_to_email,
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
                revision_created_by_email=revision_created_by_email,
                revision_created_at=revision.created_at,
                test_case_version=test_case_version,
                attachment_ids=attachment_ids,
                attachments=attachments,
                references=[
                    ExecutionReferenceGroup(
                        reference_type=reference_type,
                        references=references,
                    )
                    for reference_type, references in references_by_type.items()
                ],
            )
        ]

    def get_many(
        self,
        request: ExecutionGetManyServiceRequest,
    ) -> list[ExecutionGetResponse]:
        if not request.execution_ids:
            return []

        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        selected_status_set_ids = (
            self.db.query(TestCaseVersions.status_set_id)
            .join(
                Executions,
                Executions.test_case_version_id == TestCaseVersions.id,
            )
            .filter(Executions.id.in_(request.execution_ids))
            .distinct()
        )
        status_aggregates = (
            self.db.query(
                Statuses.status_set_id.label("status_set_id"),
                func.jsonb_agg(
                    aggregate_order_by(
                        func.jsonb_build_object(
                            "id",
                            Statuses.id,
                            "name",
                            Statuses.name,
                            "description",
                            Statuses.description,
                            "background_color",
                            Statuses.background_color,
                            "detail_color",
                            Statuses.detail_color,
                        ),
                        Statuses.id,
                    )
                ).label("statuses"),
            )
            .filter(Statuses.status_set_id.in_(selected_status_set_ids))
            .group_by(Statuses.status_set_id)
            .subquery()
        )
        attachment_aggregates = (
            self.db.query(
                Attachments.execution_id.label("execution_id"),
                func.jsonb_agg(
                    aggregate_order_by(
                        func.jsonb_build_object(
                            "id",
                            Attachments.id,
                            "name",
                            Attachments.name,
                        ),
                        Attachments.id,
                    )
                ).label("attachments"),
            )
            .filter(Attachments.execution_id.in_(request.execution_ids))
            .group_by(Attachments.execution_id)
            .subquery()
        )

        source_execution = aliased(Executions)
        related_execution = aliased(Executions)
        source_run = aliased(Runs)
        related_run = aliased(Runs)
        reference_scope = (
            source_run.project_id.in_(accessible_project_ids),
            related_run.project_id.in_(accessible_project_ids),
        )
        source_references = (
            self.db.query(
                ExecutionRelationships.execution_id.label("execution_id"),
                ExecutionRelationships.relation_type_id.label(
                    "relation_type_id"
                ),
                ExecutionRelationships.execution_id.label("source_id"),
                ExecutionRelationships.related_execution_id.label("related_id"),
            )
            .join(
                source_execution,
                source_execution.id == ExecutionRelationships.execution_id,
            )
            .join(
                related_execution,
                related_execution.id
                == ExecutionRelationships.related_execution_id,
            )
            .join(source_run, source_run.id == source_execution.run_id)
            .join(related_run, related_run.id == related_execution.run_id)
            .filter(
                ExecutionRelationships.execution_id.in_(request.execution_ids),
                *reference_scope,
            )
        )
        target_references = (
            self.db.query(
                ExecutionRelationships.related_execution_id.label(
                    "execution_id"
                ),
                ExecutionRelationships.relation_type_id.label(
                    "relation_type_id"
                ),
                ExecutionRelationships.execution_id.label("source_id"),
                ExecutionRelationships.related_execution_id.label("related_id"),
            )
            .join(
                source_execution,
                source_execution.id == ExecutionRelationships.execution_id,
            )
            .join(
                related_execution,
                related_execution.id
                == ExecutionRelationships.related_execution_id,
            )
            .join(source_run, source_run.id == source_execution.run_id)
            .join(related_run, related_run.id == related_execution.run_id)
            .filter(
                ExecutionRelationships.related_execution_id.in_(
                    request.execution_ids
                ),
                ExecutionRelationships.execution_id
                != ExecutionRelationships.related_execution_id,
                *reference_scope,
            )
        )
        reference_rows = source_references.union_all(target_references).subquery()
        references_by_type = (
            self.db.query(
                reference_rows.c.execution_id,
                ExecutionRelationshipTypes.name.label("reference_type"),
                func.jsonb_agg(
                    aggregate_order_by(
                        func.jsonb_build_object(
                            "execution_id",
                            reference_rows.c.source_id,
                            "related_execution_id",
                            reference_rows.c.related_id,
                        ),
                        reference_rows.c.source_id,
                        reference_rows.c.related_id,
                    )
                ).label("references"),
            )
            .join(
                ExecutionRelationshipTypes,
                ExecutionRelationshipTypes.id
                == reference_rows.c.relation_type_id,
            )
            .group_by(
                reference_rows.c.execution_id,
                ExecutionRelationshipTypes.name,
            )
            .subquery()
        )
        reference_aggregates = (
            self.db.query(
                references_by_type.c.execution_id,
                func.jsonb_agg(
                    aggregate_order_by(
                        func.jsonb_build_object(
                            "reference_type",
                            references_by_type.c.reference_type,
                            "references",
                            references_by_type.c.references,
                        ),
                        references_by_type.c.reference_type,
                    )
                ).label("references"),
            )
            .group_by(references_by_type.c.execution_id)
            .subquery()
        )

        creator = aliased(Users)
        starter = aliased(Users)
        assignee = aliased(Users)
        revision_creator = aliased(Users)
        latest_revision_number = (
            self.db.query(func.max(ExecutionRevisions.revision_number))
            .filter(ExecutionRevisions.execution_id == Executions.id)
            .correlate(Executions)
            .scalar_subquery()
        )
        version_is_visible = and_(
            TestSuites.active.is_(True),
            visible_test_suite_filter(
                self.project_permission_queries,
                request.user_id,
            ),
        )
        execution_rows = (
            self.db.query(
                Executions,
                TestCaseVersions,
                TestSuites.name,
                creator.email,
                ExecutionRevisions,
                revision_creator.email,
                starter.email,
                assignee.email,
                Categories.id,
                Categories.name,
                EnvironmentShapes.environment_shape,
                version_is_visible,
                status_aggregates.c.statuses,
                attachment_aggregates.c.attachments,
                reference_aggregates.c.references,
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
            .join(creator, creator.id == Executions.created_by)
            .join(
                ExecutionRevisions,
                and_(
                    ExecutionRevisions.execution_id == Executions.id,
                    ExecutionRevisions.revision_number
                    == latest_revision_number,
                ),
            )
            .join(
                revision_creator,
                revision_creator.id == ExecutionRevisions.created_by,
            )
            .outerjoin(starter, starter.id == ExecutionRevisions.started_by)
            .outerjoin(assignee, assignee.id == ExecutionRevisions.assigned_to)
            .outerjoin(
                status_aggregates,
                status_aggregates.c.status_set_id
                == TestCaseVersions.status_set_id,
            )
            .outerjoin(
                attachment_aggregates,
                attachment_aggregates.c.execution_id == Executions.id,
            )
            .outerjoin(
                reference_aggregates,
                reference_aggregates.c.execution_id == Executions.id,
            )
            .filter(
                Executions.id.in_(request.execution_ids),
                Runs.project_id.in_(accessible_project_ids),
            )
            .all()
        )
        if {row[0].id for row in execution_rows} != set(request.execution_ids):
            return []

        responses_by_id = {}
        for row in execution_rows:
            (
                execution,
                version,
                test_suite_name,
                created_by_email,
                revision,
                revision_created_by_email,
                started_by_email,
                assigned_to_email,
                category_id,
                category_name,
                environment_shape,
                is_version_visible,
                statuses_data,
                attachments_data,
                references_data,
            ) = row
            test_case_version = None
            if is_version_visible:
                statuses = [
                    StatusResponse(**status)
                    for status in (statuses_data or [])
                ]
                test_case_version = RunTestCaseVersionResponse(
                    id=version.id,
                    test_case_id=version.test_case_id,
                    created_by=version.created_by,
                    category_id=category_id,
                    category_name=category_name,
                    test_suite_name=test_suite_name,
                    status_set_id=version.status_set_id,
                    environment_shape_id=version.environment_shape_id,
                    environment_shape=environment_shape,
                    release_ready=version.release_ready,
                    parent_version_id=version.parent_version_id,
                    copied_from_version_id=version.copied_from_version_id,
                    name=version.name,
                    description=version.description,
                    steps=version.steps,
                    expected_result=version.expected_result,
                    created_at=version.created_at,
                    statuses=statuses,
                )
            responses_by_id[execution.id] = ExecutionGetResponse(
                id=execution.id,
                run_id=execution.run_id,
                test_case_version_id=execution.test_case_version_id,
                test_suite_name=test_suite_name,
                environment=revision.environment,
                created_by=execution.created_by,
                created_by_email=created_by_email,
                started_by=revision.started_by,
                started_by_email=started_by_email,
                assigned_to=revision.assigned_to,
                assigned_to_email=assigned_to_email,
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
                revision_created_by_email=revision_created_by_email,
                revision_created_at=revision.created_at,
                test_case_version=test_case_version,
                attachment_ids=[
                    attachment["id"] for attachment in (attachments_data or [])
                ],
                attachments=[
                    ExecutionAttachmentResponse(**attachment)
                    for attachment in (attachments_data or [])
                ],
                references=[
                    ExecutionReferenceGroup(
                        reference_type=reference["reference_type"],
                        references=[
                            ExecutionReference(**item)
                            for item in reference["references"]
                        ],
                    )
                    for reference in (references_data or [])
                ],
            )
        return [
            responses_by_id[execution_id]
            for execution_id in request.execution_ids
        ]

    async def attach(
        self,
        request: ExecutionAttachmentUploadServiceRequest,
    ) -> ExecutionAttachmentResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == request.execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == request.execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        revision = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if revision is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if revision.started_at is None:
            raise ValueError("Execution must be started before attaching a file.")
        if not revision.running:
            raise ValueError("Execution must be running to attach a file.")
        if run.done_at is not None:
            raise ValueError("Attachments cannot be added to a closed run.")
        if revision.completed_at is not None:
            raise ValueError("Attachments cannot be added to a completed execution.")
        if not revision.valid:
            raise ValueError("Attachments cannot be added to an invalid execution.")

        filename = request.file.filename
        if not filename:
            raise ValueError("An uploaded file must have a filename.")
        original_filename = Path(filename.replace("\\", "/")).name
        if len(original_filename) > 255:
            raise ValueError("The uploaded filename must be at most 255 characters.")
        extension = Path(original_filename).suffix.lower()
        allowed_extensions = {
            allowed_extension.lower()
            for allowed_extension in settings.ALLOWED_FILE_EXTENSIONS
        }
        if not extension or extension not in allowed_extensions:
            raise ValueError("The uploaded file extension is not allowed.")

        date_directory = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        stored_filename = f"{uuid4()}{extension}"
        relative_path = Path(date_directory) / stored_filename
        upload_root = Path(settings.UPLOAD_DIR)
        destination = upload_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)

        total_bytes = 0
        database_committed = False
        try:
            async with aiofiles.open(destination, "wb") as destination_file:
                while chunk := await request.file.read(settings.CHUNK_SIZE):
                    total_bytes += len(chunk)
                    if total_bytes > settings.MAX_FILE_SIZE:
                        raise AttachmentTooLargeError(
                            "The uploaded file exceeds the configured maximum size."
                        )
                    await destination_file.write(chunk)

            execution.timeline_sequence += 1
            attachment = Attachments(
                name=original_filename,
                execution_id=execution.id,
                attached_sequence=execution.timeline_sequence,
                uploaded_by=request.user_id,
                original_filename=original_filename,
                relative_path=relative_path.as_posix(),
            )
            self.db.add(attachment)
            self.db.flush()
            response = ExecutionAttachmentResponse(
                id=attachment.id,
                name=attachment.name,
            )
            self.db.commit()
            database_committed = True
            return response
        finally:
            if not database_committed:
                self.db.rollback()
                destination.unlink(missing_ok=True)

    def get_attachments(
        self,
        request: ExecutionAttachmentsQueryServiceRequest,
    ) -> list[ExecutionAttachmentResponse]:
        if not request.queries:
            return []

        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        execution_filters = [
            Attachments.execution_id.in_(query.execution_ids)
            for query in request.queries
        ]
        attachment_rows = (
            self.db.query(Attachments.id, Attachments.name)
            .join(Executions, Executions.id == Attachments.execution_id)
            .join(Runs, Runs.id == Executions.run_id)
            .filter(
                Runs.project_id.in_(accessible_project_ids),
                or_(*execution_filters),
            )
            .order_by(Attachments.id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        return [
            ExecutionAttachmentResponse(id=attachment_id, name=name)
            for attachment_id, name in attachment_rows
        ]

    def assign_executions(
        self,
        request: ExecutionAssignmentServiceRequest,
    ) -> list[ExecutionAssignmentResponse]:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        execution_scope_rows = (
            self.db.query(Executions.id, Executions.run_id, Runs.project_id)
            .join(Runs, Runs.id == Executions.run_id)
            .filter(
                Executions.id.in_(request.execution_ids),
                Runs.project_id.in_(accessible_project_ids),
            )
            .all()
        )
        if {execution_id for execution_id, _, _ in execution_scope_rows} != set(
            request.execution_ids
        ):
            raise ProjectPermissionDenied(
                "One or more executions do not exist or are not accessible."
            )

        run_id_by_execution_id = {
            execution_id: run_id
            for execution_id, run_id, _ in execution_scope_rows
        }
        run_ids = set(run_id_by_execution_id.values())
        runs = (
            self.db.query(Runs)
            .filter(
                Runs.id.in_(run_ids),
                Runs.project_id.in_(accessible_project_ids),
            )
            .order_by(Runs.id)
            .with_for_update()
            .all()
        )
        runs_by_id = {run.id: run for run in runs}
        executions = (
            self.db.query(Executions)
            .filter(Executions.id.in_(request.execution_ids))
            .order_by(Executions.id)
            .with_for_update()
            .all()
        )
        executions_by_id = {execution.id: execution for execution in executions}
        if (
            len(runs_by_id) != len(run_ids)
            or set(executions_by_id) != set(request.execution_ids)
        ):
            raise ProjectPermissionDenied(
                "One or more executions do not exist or are not accessible."
            )

        selected_rows = [
            (
                executions_by_id[execution_id],
                runs_by_id[run_id_by_execution_id[execution_id]],
            )
            for execution_id in request.execution_ids
        ]
        latest_revisions = {}
        for revision in (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id.in_(request.execution_ids))
            .order_by(
                ExecutionRevisions.execution_id,
                ExecutionRevisions.revision_number.desc(),
            )
            .all()
        ):
            latest_revisions.setdefault(revision.execution_id, revision)

        for execution, run in selected_rows:
            revision = latest_revisions.get(execution.id)
            if revision is None:
                raise RuntimeError(
                    f"Execution {execution.id} has no initial revision."
                )
            if run.done_at is not None:
                raise ValueError("A closed run cannot change execution assignment.")
            if revision.completed_at is not None:
                raise ValueError(
                    "A completed execution cannot change assignment."
                )
            if revision.valid is False:
                raise ValueError("An invalid execution cannot be assigned.")
            if revision.started_at is not None:
                if run.started_at is None:
                    raise ValueError(
                        "Run must be started before changing assignment on a started execution."
                    )
                if revision.running:
                    raise ValueError(
                        "Pause the execution before changing its assignment."
                    )

        if request.assigned_to is not None:
            project_ids = {run.project_id for _, run in selected_rows}
            member_project_ids = {
                project_id
                for (project_id,) in self.db.query(ProjectMembers.project_id)
                .filter(
                    ProjectMembers.project_id.in_(project_ids),
                    ProjectMembers.user_id == request.assigned_to,
                )
                .all()
            }
            if member_project_ids != project_ids:
                raise ValueError(
                    "The assignee must be a member of every selected run's project."
                )

        responses = []
        for execution, _ in selected_rows:
            revision = latest_revisions[execution.id]
            if revision.assigned_to != request.assigned_to:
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
                    if field == "assigned_to":
                        state[field] = deepcopy(request.assigned_to)
                    else:
                        state[field] = deepcopy(getattr(revision, field))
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
                    action="assigned",
                    created_at=datetime.now(timezone.utc),
                    created_by=request.user_id,
                    **state,
                )
                self.db.add(revision)
                self.db.flush()
            responses.append(
                ExecutionAssignmentResponse(
                    id=execution.id,
                    assigned_to=revision.assigned_to,
                    running=revision.running,
                    state=revision.state,
                    revision_number=revision.revision_number,
                    revision_created_by=revision.created_by,
                    revision_created_at=revision.created_at,
                )
            )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return responses

    def invalidate_execution(
        self,
        request: ExecutionInvalidateServiceRequest,
    ) -> ExecutionInvalidateResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == request.execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == request.execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        current = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if current is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if run.started_at is None or current.started_at is None:
            raise ValueError(
                "Only a started execution in a started run can be invalidated."
            )
        if run.done_at is not None:
            raise ValueError("An execution in a closed run cannot be invalidated.")
        if current.completed_at is not None:
            raise ValueError("A completed execution cannot be invalidated.")
        if current.valid is False:
            raise ValueError("Execution has already been invalidated.")

        relation_type = (
            self.db.query(ExecutionRelationshipTypes)
            .filter(ExecutionRelationshipTypes.name == "INVALIDATION")
            .first()
        )
        if relation_type is None:
            raise RuntimeError(
                "The INVALIDATION execution relationship type is not seeded."
            )

        replacement = Executions(
            run_id=execution.run_id,
            test_case_version_id=execution.test_case_version_id,
            created_by=request.user_id,
        )
        try:
            self.db.add(replacement)
            self.db.flush()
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
                if field == "valid":
                    state[field] = False
                elif field == "running":
                    state[field] = False
                elif field == "state":
                    state[field] = ExecutionState.INVALIDATED
                else:
                    state[field] = deepcopy(getattr(current, field))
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
            invalidated_revision = ExecutionRevisions(
                execution_id=execution.id,
                revision_number=revision_number,
                timeline_sequence=execution.timeline_sequence,
                action="invalidated",
                created_at=datetime.now(timezone.utc),
                created_by=request.user_id,
                **state,
            )
            self.db.add(invalidated_revision)
            self.db.flush()

            state = {}
            for field in state_fields:
                if field == "environment":
                    state[field] = deepcopy(current.environment)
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
                .filter(ExecutionRevisions.execution_id == replacement.id)
                .scalar()
                + 1
            )
            replacement.timeline_sequence += 1
            created_revision = ExecutionRevisions(
                execution_id=replacement.id,
                revision_number=revision_number,
                timeline_sequence=replacement.timeline_sequence,
                action="created",
                created_at=datetime.now(timezone.utc),
                created_by=request.user_id,
                **state,
            )
            self.db.add(created_revision)
            self.db.flush()
            self.db.add(
                ExecutionRelationships(
                    execution_id=execution.id,
                    related_execution_id=replacement.id,
                    relation_type_id=relation_type.id,
                )
            )
            self.db.flush()
            response = ExecutionInvalidateResponse(
                invalidated_execution_id=execution.id,
                replacement_execution_id=replacement.id,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def download_attachment(
        self,
        request: ExecutionAttachmentDownloadServiceRequest,
    ) -> ExecutionAttachmentDownloadResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        attachment_row = (
            self.db.query(Attachments, Executions, Runs)
            .join(Executions, Executions.id == Attachments.execution_id)
            .join(Runs, Runs.id == Executions.run_id)
            .filter(
                Attachments.id == request.attachment_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .first()
        )
        if attachment_row is None:
            raise ProjectPermissionDenied(
                "Attachment does not exist or is not accessible."
            )

        attachment, _, _ = attachment_row
        upload_root = Path(settings.UPLOAD_DIR).resolve()
        relative_path = Path(attachment.relative_path)
        if relative_path.is_absolute():
            raise ValueError("Attachment path is not a relative upload path.")
        file_path = (upload_root / relative_path).resolve()
        if not file_path.is_relative_to(upload_root):
            raise ValueError("Attachment path escapes the configured upload root.")
        if not file_path.is_file():
            raise FileNotFoundError("Attachment file is missing from storage.")
        return ExecutionAttachmentDownloadResponse(
            file_path=str(file_path),
            filename=attachment.original_filename,
        )

    def start_execution(
        self,
        request: ExecutionStartServiceRequest,
    ) -> ExecutionStartResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == request.execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == request.execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        current = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if current is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if run.started_at is None:
            raise ValueError("Run must be started before an execution.")
        if run.done_at is not None:
            raise ValueError("A closed run cannot start an execution.")
        if current.completed_at is not None:
            raise ValueError("A completed execution cannot be started.")
        if current.valid is False:
            raise ValueError("An invalid execution cannot be started.")
        if current.started_at is not None:
            raise ValueError("Execution has already been started.")
        if current.assigned_to != request.user_id:
            raise ProjectPermissionDenied(
                "The execution must be assigned to the caller before it can be started."
            )

        started_at = datetime.now(timezone.utc)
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
            if field == "started_at":
                state[field] = deepcopy(started_at)
            elif field == "started_by":
                state[field] = deepcopy(request.user_id)
            elif field == "running":
                state[field] = True
            elif field == "state":
                state[field] = ExecutionState.IN_PROGRESS
            else:
                state[field] = deepcopy(getattr(current, field))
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
            action="started",
            created_at=datetime.now(timezone.utc),
            created_by=request.user_id,
            **state,
        )
        self.db.add(revision)
        self.db.flush()
        response = ExecutionStartResponse(
            id=execution.id,
            started_at=started_at,
            started_by=request.user_id,
            assigned_to=revision.assigned_to,
            running=revision.running,
            state=revision.state,
            revision_number=revision.revision_number,
            revision_created_by=revision.created_by,
            revision_created_at=revision.created_at,
        )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def _transition_execution_running_state(
        self,
        *,
        execution_id: int,
        user_id: int,
        running: bool,
        state: str,
        action: str,
    ) -> ExecutionStateTransitionResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        current = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if current is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if run.started_at is None:
            raise ValueError("Run must be started before changing execution state.")
        if run.done_at is not None:
            raise ValueError("Execution state cannot change after run closure.")
        if current.started_at is None:
            raise ValueError(
                "Execution must be started before it can be paused or resumed."
            )
        if current.completed_at is not None:
            raise ValueError("A completed execution cannot be paused or resumed.")
        if current.valid is False:
            raise ValueError("An invalid execution cannot be paused or resumed.")
        if current.running == running:
            if running:
                raise ValueError("Execution is already running.")
            raise ValueError("Execution is already stopped.")
        if running and current.assigned_to != user_id:
            raise ProjectPermissionDenied(
                "The execution must be assigned to the caller before it can be resumed."
            )

        transition_at = datetime.now(timezone.utc)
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
                revision_state[field] = running
            elif field == "state":
                revision_state[field] = state
            else:
                revision_state[field] = deepcopy(getattr(current, field))
        revision_number = (
            self.db.query(
                func.coalesce(func.max(ExecutionRevisions.revision_number), 0)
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
            action=action,
            created_at=transition_at,
            created_by=user_id,
            **revision_state,
        )
        self.db.add(revision)
        self.db.flush()
        response = ExecutionStateTransitionResponse(
            id=execution.id,
            running=revision.running,
            state=revision.state,
            revision_number=revision.revision_number,
            revision_created_by=revision.created_by,
            revision_created_at=revision.created_at,
        )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def pause_execution(
        self,
        request: ExecutionPauseServiceRequest,
    ) -> ExecutionStateTransitionResponse:
        return self._transition_execution_running_state(
            execution_id=request.execution_id,
            user_id=request.user_id,
            running=False,
            state=ExecutionState.PAUSED,
            action="paused",
        )

    def resume_execution(
        self,
        request: ExecutionResumeServiceRequest,
    ) -> ExecutionStateTransitionResponse:
        return self._transition_execution_running_state(
            execution_id=request.execution_id,
            user_id=request.user_id,
            running=True,
            state=ExecutionState.IN_PROGRESS,
            action="resumed",
        )

    def update_execution(
        self,
        request: ExecutionUpdateServiceRequest,
    ) -> ExecutionUpdateResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == request.execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == request.execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        current = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if current is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if run.started_at is None:
            raise ValueError("Run must be started before execution work.")
        if run.done_at is not None:
            raise ValueError("Execution work is not allowed after run closure.")
        if current.completed_at is not None:
            raise ValueError("A completed execution cannot be updated.")
        if current.started_at is None:
            raise ValueError("Execution must be started before it can be updated.")
        if not current.running:
            raise ValueError("Execution must be running before it can be updated.")
        if current.valid is False:
            raise ValueError("An invalid execution cannot be updated.")

        version = (
            self.db.query(TestCaseVersions)
            .options(
                joinedload(TestCaseVersions.environment_shape),
                joinedload(TestCaseVersions.test_case)
                .joinedload(TestCases.category)
                .joinedload(Categories.test_suite),
            )
            .filter(TestCaseVersions.id == execution.test_case_version_id)
            .first()
        )
        if version is None:
            raise RuntimeError(
                f"Test-case version {execution.test_case_version_id} is missing."
            )

        if "status_id" in request.model_fields_set and request.status_id is not None:
            status_exists = (
                self.db.query(Statuses.id)
                .filter(
                    Statuses.id == request.status_id,
                    Statuses.status_set_id == version.status_set_id,
                )
                .first()
            )
            if status_exists is None:
                raise ValueError(
                    "Status must belong to the test-case version's status set."
                )

        changes: dict[str, Any] = {}
        if "environment" in request.model_fields_set:
            if request.environment is None:
                raise ValueError("Environment updates must be an object patch.")
            if version.environment_shape is None:
                if version.environment_shape_id is not None:
                    raise RuntimeError(
                        "Environment shape is missing for test-case version "
                        f"{version.id}."
                    )
                raise ValueError(
                    "This test-case version does not accept environment updates."
                )
            if current.environment is None:
                raise RuntimeError(
                    "Execution environment is missing for a shaped test-case "
                    f"version {version.id}."
                )

            environment_schema = version.environment_shape.environment_shape
            if not isinstance(environment_schema, dict):
                raise RuntimeError(
                    f"Environment shape for version {version.id} is not an object."
                )
            properties = environment_schema.get("properties")
            if not isinstance(properties, dict):
                raise RuntimeError(
                    f"Environment shape for version {version.id} has no "
                    "valid properties object."
                )
            mutable_properties: set[str] = set()
            for property_name, property_schema in properties.items():
                if not isinstance(property_schema, dict):
                    raise RuntimeError(
                        f"Environment property {property_name!r} in shape for "
                        f"version {version.id} is not an object."
                    )
                mutability = property_schema.get("x-mutability")
                if mutability not in {"mutable", "immutable"}:
                    raise RuntimeError(
                        f"Environment property {property_name!r} in shape for "
                        f"version {version.id} has invalid x-mutability."
                    )
                if mutability == "mutable":
                    mutable_properties.add(property_name)

            requested_properties = set(request.environment)
            invalid_properties = requested_properties - mutable_properties
            if invalid_properties:
                raise ValueError(
                    "Environment updates may include only mutable properties; "
                    f"invalid properties: {sorted(invalid_properties)}"
                )

            updated_environment = deepcopy(current.environment)
            updated_environment.update(request.environment)
            shape = version.environment_shape
            if shape is None:
                if version.environment_shape_id is not None:
                    raise RuntimeError(
                        "Environment shape is missing for test-case version "
                        f"{version.id}."
                    )
                if updated_environment is not None:
                    raise ValueError(
                        "Test-case version "
                        f"{version.id} does not accept environment data."
                    )
            else:
                try:
                    Draft202012Validator(shape.environment_shape).validate(
                        updated_environment
                    )
                except JsonSchemaValidationError as exc:
                    raise ValueError(
                        "Invalid environment data for test-case version "
                        f"{version.id}: {exc.message}"
                    ) from exc
            if updated_environment != current.environment:
                changes["environment"] = updated_environment

        if "status_id" in request.model_fields_set:
            if request.status_id != current.status_id:
                changes["status_id"] = request.status_id
        if "actual_result" in request.model_fields_set:
            if request.actual_result != current.actual_result:
                changes["actual_result"] = request.actual_result

        revision = current
        if changes:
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
                if field in changes:
                    state[field] = deepcopy(changes[field])
                else:
                    state[field] = deepcopy(getattr(current, field))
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
                action="updated",
                created_at=datetime.now(timezone.utc),
                created_by=request.user_id,
                **state,
            )
            self.db.add(revision)
            self.db.flush()
        response = ExecutionUpdateResponse(
            id=execution.id,
            status_id=revision.status_id,
            actual_result=revision.actual_result,
            environment=revision.environment,
            completed_at=revision.completed_at,
            completed_by=revision.completed_by,
            running=revision.running,
            state=revision.state,
            revision_number=revision.revision_number,
            revision_created_by=revision.created_by,
            revision_created_at=revision.created_at,
        )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def complete_execution(
        self,
        request: ExecutionCompleteServiceRequest,
    ) -> ExecutionCompleteResponse:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        )
        run_id = (
            self.db.query(Executions.run_id)
            .filter(Executions.id == request.execution_id)
            .scalar()
        )
        if run_id is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        run = (
            self.db.query(Runs)
            .filter(
                Runs.id == run_id,
                Runs.project_id.in_(accessible_project_ids),
            )
            .with_for_update()
            .first()
        )
        if run is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        execution = (
            self.db.query(Executions)
            .filter(
                Executions.id == request.execution_id,
                Executions.run_id == run.id,
            )
            .with_for_update()
            .first()
        )
        if execution is None:
            raise ProjectPermissionDenied(
                "Execution does not exist or is not accessible."
            )
        current = (
            self.db.query(ExecutionRevisions)
            .filter(ExecutionRevisions.execution_id == execution.id)
            .order_by(ExecutionRevisions.revision_number.desc())
            .first()
        )
        if current is None:
            raise RuntimeError(f"Execution {execution.id} has no initial revision.")
        if run.started_at is None or current.started_at is None:
            raise ValueError(
                "Only a started execution in a started run can be completed."
            )
        if run.done_at is not None:
            raise ValueError("An execution in a closed run cannot be completed.")
        if current.completed_at is not None:
            raise ValueError("Execution has already been completed.")
        if current.valid is False:
            raise ValueError("An invalid execution cannot be completed.")

        completed_at = datetime.now(timezone.utc)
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
            if field == "completed_at":
                state[field] = deepcopy(completed_at)
            elif field == "completed_by":
                state[field] = deepcopy(request.user_id)
            elif field == "running":
                state[field] = False
            elif field == "state":
                state[field] = ExecutionState.COMPLETED
            else:
                state[field] = deepcopy(getattr(current, field))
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
            action="completed",
            created_at=datetime.now(timezone.utc),
            created_by=request.user_id,
            **state,
        )
        self.db.add(revision)
        self.db.flush()
        response = ExecutionCompleteResponse(
            id=execution.id,
            assigned_to=revision.assigned_to,
            started_at=revision.started_at,
            started_by=revision.started_by,
            status_id=revision.status_id,
            actual_result=revision.actual_result,
            environment=revision.environment,
            valid=revision.valid,
            running=revision.running,
            state=revision.state,
            completed_at=completed_at,
            completed_by=request.user_id,
            revision_number=revision.revision_number,
            revision_created_by=revision.created_by,
            revision_created_at=revision.created_at,
        )
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response

    def history(
        self,
        request: ExecutionHistoryQueryServiceRequest,
    ) -> list[ExecutionHistoryResponse]:
        accessible_project_ids = self.project_permission_queries.projects_with_permission(
            user_id=request.user_id,
            permission=ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        )
        accessible_execution_ids = {
            execution_id
            for (execution_id,) in (
                self.db.query(Executions.id)
                .join(Runs, Runs.id == Executions.run_id)
                .filter(
                    Executions.id.in_(request.execution_ids),
                    Runs.project_id.in_(accessible_project_ids),
                )
                .all()
            )
        }
        if accessible_execution_ids != set(request.execution_ids):
            raise ProjectPermissionDenied(
                "One or more executions do not exist or are not accessible."
            )

        actor = aliased(Users)
        rows = (
            self.db.query(ExecutionRevisions, actor)
            .join(actor, actor.id == ExecutionRevisions.created_by)
            .filter(
                ExecutionRevisions.execution_id.in_(request.execution_ids)
            )
            .order_by(
                ExecutionRevisions.execution_id,
                ExecutionRevisions.revision_number,
            )
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        if not rows:
            return []

        last_sequence_by_execution: dict[int, int] = {}
        for revision, _ in rows:
            last_sequence_by_execution[revision.execution_id] = max(
                last_sequence_by_execution.get(revision.execution_id, 0),
                revision.timeline_sequence,
            )
        attachment_timeline_filters = [
            and_(
                Attachments.execution_id == execution_id,
                Attachments.attached_sequence <= timeline_sequence,
            )
            for execution_id, timeline_sequence
            in last_sequence_by_execution.items()
        ]
        attachment_rows = (
            self.db.query(
                Attachments.execution_id,
                Attachments.id,
                Attachments.name,
                Attachments.uploaded_at,
                Attachments.uploaded_by,
                Attachments.attached_sequence,
            )
            .filter(
                or_(*attachment_timeline_filters),
            )
            .order_by(Attachments.execution_id, Attachments.attached_sequence)
            .all()
        )
        attachments_by_execution: dict[
            int,
            list[tuple[int, str, datetime | None, int, int]],
        ] = {}
        for (
            execution_id,
            attachment_id,
            name,
            uploaded_at,
            uploaded_by,
            attached_sequence,
        ) in attachment_rows:
            attachments_by_execution.setdefault(execution_id, []).append(
                (
                    attachment_id,
                    name,
                    uploaded_at,
                    uploaded_by,
                    attached_sequence,
                )
            )

        return [
            ExecutionHistoryResponse(
                execution_id=revision.execution_id,
                revision_number=revision.revision_number,
                timeline_sequence=revision.timeline_sequence,
                action=revision.action,
                created_at=revision.created_at,
                created_by=actor.id,
                created_by_first_name=actor.first_name,
                created_by_last_name=actor.last_name,
                created_by_email=actor.email,
                assigned_to=revision.assigned_to,
                started_at=revision.started_at,
                started_by=revision.started_by,
                completed_at=revision.completed_at,
                completed_by=revision.completed_by,
                running=revision.running,
                state=revision.state,
                status_id=revision.status_id,
                actual_result=revision.actual_result,
                environment=revision.environment,
                valid=revision.valid,
                attachment_ids=[
                    attachment_id
                    for (
                        attachment_id,
                        _,
                        _,
                        _,
                        attached_sequence,
                    )
                    in attachments_by_execution.get(revision.execution_id, [])
                    if attached_sequence <= revision.timeline_sequence
                ],
                attachments=[
                    ExecutionHistoryAttachmentResponse(
                        id=attachment_id,
                        name=name,
                        uploaded_at=uploaded_at,
                        uploaded_by=uploaded_by,
                    )
                    for (
                        attachment_id,
                        name,
                        uploaded_at,
                        uploaded_by,
                        attached_sequence,
                    ) in attachments_by_execution.get(
                        revision.execution_id,
                        [],
                    )
                    if attached_sequence <= revision.timeline_sequence
                ],
            )
            for revision, actor in rows
        ]
