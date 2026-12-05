from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TestCaseVersionResponse(BaseModel):
    id: int
    test_case_id: int
    created_by: int
    status_set_id: int
    environment_shape_id: int | None
    environment_shape: dict[str, Any] | None
    release_ready: bool | None
    parent_version_id: int | None
    copied_from_version_id: int | None
    name: str | None
    description: str | None
    steps: str | None
    expected_result: str | None
    created_at: datetime | None


class TestCaseVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str | None = None
    steps: str | None = None
    expected_result: str | None = None
    environment_shape_id: int | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Test-case name cannot be empty.")
        return value


class TestCaseVersionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_version_id: int
    status_set_id: int | None = None
    environment_shape_id: int | None = None
    name: str | None = None
    description: str | None = None
    steps: str | None = None
    expected_result: str | None = None


class TestCaseVersionUpdateServiceRequest(TestCaseVersionUpdateRequest):
    test_case_id: int
    user_id: int


class TestCaseRollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: int


class TestCaseRollbackServiceRequest(TestCaseRollbackRequest):
    test_case_id: int
    user_id: int
