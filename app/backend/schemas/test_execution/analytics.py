from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator


class ExecutionAnalyticsQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completed_from: date | None = None
    completed_to: date | None = None

    @model_validator(mode="after")
    def validate_completion_range(self) -> "ExecutionAnalyticsQueryRequest":
        if (
            self.completed_from is not None
            and self.completed_to is not None
            and self.completed_from > self.completed_to
        ):
            raise ValueError("completed_from must not be after completed_to.")
        return self


class ExecutionTimingCoverageResponse(BaseModel):
    execution_count: int
    usable_execution_count: int
    complete: bool
    coverage_state: Literal["complete", "partial", "unavailable"]


class ExecutionStatusCountResponse(BaseModel):
    status_id: int | None
    status_name: str
    execution_count: int
    background_color: str | None


class ExecutionStatusSetCountResponse(BaseModel):
    status_set_id: int
    statuses: list[ExecutionStatusCountResponse]


class CategoryExecutionAggregateResponse(BaseModel):
    category_id: int
    category_name: str
    test_suite_id: int
    test_suite_name: str
    done_execution_count: int
    all_execution_count: int
    status_sets: list[ExecutionStatusSetCountResponse]


class EnvironmentExecutionAggregateResponse(BaseModel):
    environment_shape_id: int | None
    environment: dict[str, Any] | None
    done_execution_count: int
    all_execution_count: int
    status_sets: list[ExecutionStatusSetCountResponse]


class RunCategoryAggregateResponse(BaseModel):
    run_id: int
    run_name: str
    run_span_seconds: float | None
    total_effort_seconds: float | None
    timing_provisional: bool
    timing_coverage: ExecutionTimingCoverageResponse
    categories: list[CategoryExecutionAggregateResponse]


class RunEnvironmentAggregateResponse(BaseModel):
    run_id: int
    run_name: str
    run_span_seconds: float | None
    total_effort_seconds: float | None
    timing_provisional: bool
    timing_coverage: ExecutionTimingCoverageResponse
    environments: list[EnvironmentExecutionAggregateResponse]


class UserRunExecutionAggregateResponse(BaseModel):
    user_id: int
    user_name: str
    done_execution_count: int
    work_span_seconds: float | None
    total_effort_seconds: float | None
    timing_provisional: bool
    timing_coverage: ExecutionTimingCoverageResponse


class ProjectRunUserAggregateResponse(BaseModel):
    project_id: int
    run_id: int
    run_name: str
    done_execution_count: int
    all_execution_count: int
    run_span_seconds: float | None
    total_effort_seconds: float | None
    timing_provisional: bool
    timing_coverage: ExecutionTimingCoverageResponse
    users: list[UserRunExecutionAggregateResponse]