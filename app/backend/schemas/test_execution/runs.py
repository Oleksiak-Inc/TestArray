from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import UploadFile
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.backend.library.execution_states import ExecutionState
from app.backend.schemas.test_catalog.statuses import StatusResponse
from app.backend.schemas.common import PaginationQueryParams
from app.backend.schemas.test_catalog.test_case_versions import (
    TestCaseVersionResponse,
)


class RunCreateDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=255)
    project_id: int


class RunEnvironmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: dict[str, Any] | None


class RunExecutionGroupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_indices: list[int] = Field(min_length=1)
    test_case_version_ids: list[int] = Field(min_length=1)


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: RunCreateDetails
    environments: list[RunEnvironmentRequest] = Field(min_length=1)
    groups: list[RunExecutionGroupRequest] = Field(min_length=1)


class RunCreateServiceRequest(RunCreateRequest):
    user_id: int


class RunPopulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: int
    environments: list[RunEnvironmentRequest] = Field(min_length=1)
    groups: list[RunExecutionGroupRequest] = Field(min_length=1)


class RunPopulateServiceRequest(RunPopulateRequest):
    user_id: int


class RunExecutionBuildServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environments: list[RunEnvironmentRequest]
    groups: list[RunExecutionGroupRequest]
    user_id: int


class RunExecutionData(BaseModel):
    test_case_version_id: int
    environment: dict[str, Any] | None


class RunExecutionBuildServiceResponse(BaseModel):
    executions: list[RunExecutionData]


class RunStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: int


class RunStartServiceRequest(RunStartRequest):
    user_id: int


class RunDoneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: int


class RunDoneServiceRequest(RunDoneRequest):
    user_id: int


class ExecutionGetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: int


class ExecutionGetServiceRequest(ExecutionGetRequest):
    user_id: int


class ExecutionGetManyServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_ids: list[int] = Field(min_length=1)
    user_id: int


class ExecutionCSVExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_ids: list[int] = Field(min_length=1)

    @field_validator("execution_ids")
    @classmethod
    def require_unique_positive_execution_ids(
        cls,
        value: list[int],
    ) -> list[int]:
        if any(execution_id <= 0 for execution_id in value):
            raise ValueError("Execution IDs must be positive.")
        if len(set(value)) != len(value):
            raise ValueError("Execution IDs must be unique.")
        return value


class ExecutionStartServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: int
    user_id: int


class ExecutionPauseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(
        default=ExecutionState.PAUSED,
        min_length=1,
        max_length=255,
    )

    @field_validator("state")
    @classmethod
    def require_non_whitespace_state(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Execution state must not be empty.")
        return value


class ExecutionPauseServiceRequest(ExecutionPauseRequest):
    execution_id: int
    user_id: int


class ExecutionResumeRequest(ExecutionPauseRequest):
    state: str = Field(
        default=ExecutionState.IN_PROGRESS,
        min_length=1,
        max_length=255,
    )


class ExecutionResumeServiceRequest(ExecutionResumeRequest):
    execution_id: int
    user_id: int


class ExecutionCompleteServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: int
    user_id: int


class ExecutionHistoryQueryRequest(PaginationQueryParams):
    model_config = ConfigDict(extra="forbid")

    execution_ids: list[int] = Field(min_length=1, max_length=100)

    @field_validator("execution_ids")
    @classmethod
    def require_unique_execution_ids(cls, value: list[int]) -> list[int]:
        if any(execution_id <= 0 for execution_id in value):
            raise ValueError("Execution IDs must be positive.")
        if len(set(value)) != len(value):
            raise ValueError("Execution IDs must be unique.")
        return value


class ExecutionHistoryQueryServiceRequest(ExecutionHistoryQueryRequest):
    user_id: int


class ExecutionHistoryAttachmentResponse(BaseModel):
    id: int
    name: str
    uploaded_at: datetime | None
    uploaded_by: int


class ExecutionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: int
    status_id: int | None = None
    actual_result: str | None = None
    environment: dict[str, Any] | None = None

    @model_validator(mode="after")
    def require_update_fields(self) -> ExecutionUpdateRequest:
        if not self.model_fields_set.intersection(
            {"status_id", "actual_result", "environment"}
        ):
            raise ValueError("At least one execution field must be provided.")
        if "environment" in self.model_fields_set and self.environment == {}:
            raise ValueError("Environment patch must contain at least one field.")
        return self


class ExecutionUpdateServiceRequest(ExecutionUpdateRequest):
    user_id: int


class ExecutionAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_ids: list[int] = Field(min_length=1)
    assigned_to: int | None

    @field_validator("execution_ids")
    @classmethod
    def require_unique_execution_ids(cls, value: list[int]) -> list[int]:
        if any(execution_id <= 0 for execution_id in value):
            raise ValueError("Execution IDs must be positive.")
        if len(set(value)) != len(value):
            raise ValueError("Execution IDs must be unique.")
        return value


class ExecutionAssignmentServiceRequest(ExecutionAssignmentRequest):
    user_id: int


class ExecutionInvalidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: int


class ExecutionInvalidateServiceRequest(ExecutionInvalidateRequest):
    user_id: int


class ExecutionAttachmentDownloadServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attachment_id: int
    user_id: int


class ExecutionAttachmentUploadServiceRequest(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")

    execution_id: int
    user_id: int
    file: UploadFile


class ExecutionAttachmentsFilterParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_ids: list[int] = Field(min_length=1)


class ExecutionAttachmentsQueryRequest(PaginationQueryParams):
    model_config = ConfigDict(extra="forbid")

    queries: list[ExecutionAttachmentsFilterParams]


class ExecutionAttachmentsQueryServiceRequest(ExecutionAttachmentsQueryRequest):
    user_id: int


class RunCreateResponse(BaseModel):
    id: int
    name: str
    project_id: int
    execution_ids: list[int]
    created_at: datetime | None
    created_by: int
    started_at: datetime | None
    started_by: int | None
    done_at: datetime | None
    done_by: int | None


class RunPopulateResponse(BaseModel):
    run_id: int
    execution_ids: list[int]


class RunFilterParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: list[int] | None = None
    run_name: list[str] | None = None
    project_id: list[int] | None = None


class RunQueryRequest(PaginationQueryParams):
    model_config = ConfigDict(extra="forbid")

    queries: list[RunFilterParams]


class RunQueryServiceRequest(RunQueryRequest):
    user_id: int


class RunTestCaseVersionResponse(TestCaseVersionResponse):
    category_id: int
    category_name: str
    test_suite_name: str
    statuses: list[StatusResponse]


class ExecutionReadResponse(BaseModel):
    id: int
    run_id: int
    test_case_version_id: int
    test_suite_name: str
    environment: dict[str, Any] | None
    created_by: int
    started_by: int | None
    assigned_to: int | None
    assigned_to_first_name: str | None
    assigned_to_last_name: str | None
    assigned_to_email: str | None
    status_id: int | None
    valid: bool
    actual_result: str | None
    started_at: datetime | None
    completed_at: datetime | None
    completed_by: int | None
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime
    test_case_version: RunTestCaseVersionResponse | None


class RunResponse(BaseModel):
    id: int
    name: str
    project_id: int
    created_at: datetime | None
    created_by: int
    started_at: datetime | None
    started_by: int | None
    done_at: datetime | None
    done_by: int | None
    executions: list[ExecutionReadResponse]


class RunDoneResponse(BaseModel):
    name: str
    started_at: datetime
    done_at: datetime


class ExecutionReference(BaseModel):
    execution_id: int
    related_execution_id: int


class ExecutionReferenceGroup(BaseModel):
    reference_type: str
    references: list[ExecutionReference]


class ExecutionAttachmentResponse(BaseModel):
    id: int
    name: str


class ExecutionGetResponse(BaseModel):
    id: int
    run_id: int
    test_case_version_id: int
    test_suite_name: str
    environment: dict[str, Any] | None
    created_by: int
    created_by_email: str
    started_by: int | None
    started_by_email: str | None
    assigned_to: int | None
    assigned_to_email: str | None
    status_id: int | None
    valid: bool
    actual_result: str | None
    started_at: datetime | None
    completed_at: datetime | None
    completed_by: int | None
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_by_email: str
    revision_created_at: datetime
    test_case_version: RunTestCaseVersionResponse | None
    attachment_ids: list[int]
    attachments: list[ExecutionAttachmentResponse]
    references: list[ExecutionReferenceGroup]


class ExecutionStartResponse(BaseModel):
    id: int
    started_at: datetime
    started_by: int
    assigned_to: int
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime


class ExecutionStateTransitionResponse(BaseModel):
    id: int
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime


class ExecutionUpdateResponse(BaseModel):
    id: int
    status_id: int | None
    actual_result: str | None
    environment: dict[str, Any] | None
    completed_at: datetime | None
    completed_by: int | None
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime


class ExecutionCompleteResponse(BaseModel):
    id: int
    assigned_to: int | None
    started_at: datetime | None
    started_by: int | None
    status_id: int | None
    actual_result: str | None
    environment: dict[str, Any] | None
    valid: bool
    running: bool
    state: str
    completed_at: datetime
    completed_by: int
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime


class ExecutionHistoryResponse(BaseModel):
    execution_id: int
    revision_number: int
    timeline_sequence: int
    action: str
    created_at: datetime
    created_by: int
    created_by_first_name: str
    created_by_last_name: str
    created_by_email: str
    assigned_to: int | None
    started_at: datetime | None
    started_by: int | None
    completed_at: datetime | None
    completed_by: int | None
    running: bool
    state: str
    status_id: int | None
    actual_result: str | None
    environment: dict[str, Any] | None
    valid: bool
    attachment_ids: list[int]
    attachments: list[ExecutionHistoryAttachmentResponse]


class ExecutionAssignmentResponse(BaseModel):
    id: int
    assigned_to: int | None
    running: bool
    state: str
    revision_number: int
    revision_created_by: int
    revision_created_at: datetime


class ExecutionInvalidateResponse(BaseModel):
    invalidated_execution_id: int
    replacement_execution_id: int


class ExecutionAttachmentDownloadResponse(BaseModel):
    file_path: str
    filename: str
