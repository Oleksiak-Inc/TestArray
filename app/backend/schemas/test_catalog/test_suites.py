from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.backend.schemas.common import PaginationQueryParams
from app.backend.schemas.test_catalog.categories import CategoryResponse
from app.backend.schemas.test_catalog.test_cases import (
    TestCaseQueryResponse,
)


class TestSuiteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    project_id: int | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Test suite name cannot be empty.")
        return value


class TestSuiteCreateServiceRequest(TestSuiteCreateRequest):
    user_id: int


class TestSuiteDeleteServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_suite_id: int
    user_id: int


class TestSuiteFilterParams(BaseModel):
    test_suite_id: list[int] | None = None
    test_suite_name: list[str] | None = None
    category_id: list[int] | None = None
    category_name: list[str] | None = None
    project_id: list[int] | None = None
    project_name: list[str] | None = None


class TestSuiteQueryRequest(PaginationQueryParams):
    queries: list[TestSuiteFilterParams]


class TestSuiteQueryServiceRequest(TestSuiteQueryRequest):
    user_id: int


class TestSuiteSummaryResponse(BaseModel):
    id: int
    name: str
    project_id: int | None
    creator_id: int | None = None
    created_at: datetime | None = None


class TestSuiteResponse(TestSuiteSummaryResponse):
    categories: list[CategoryResponse]
    test_cases: list[TestCaseQueryResponse]
