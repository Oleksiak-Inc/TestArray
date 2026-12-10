from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.backend.schemas.common import PaginationQueryParams
from app.backend.schemas.test_catalog.test_case_versions import (
    TestCaseVersionCreateRequest,
    TestCaseVersionResponse,
)


class TestCaseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: int
    status_set_id: int
    initial_version: TestCaseVersionCreateRequest


class TestCaseCreateServiceRequest(TestCaseCreateRequest):
    user_id: int


class TestCaseCreateManyServiceRequest(BaseModel):
    requests: list[TestCaseCreateRequest]
    user_id: int


class TestCaseQueryFilterParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: int | None = None
    test_suite_id: int | None = None
    test_suite_name: str | None = None
    project_id: int | None = None
    category_id: int | None = None
    status_set_id: int | None = None
    environment_shape_id: int | None = None
    project_name: str | None = None
    category_name: str | None = None
    status_set_name: str | None = None
    version_name: str | None = None
    description: str | None = None
    steps: str | None = None
    expected_result: str | None = None


class TestCaseQueryResponse(BaseModel):
    id: int
    test_suite_id: int
    test_suite_name: str
    project_id: int | None
    project_name: str | None
    category_id: int
    category_name: str
    status_set_id: int
    status_set_name: str
    tip_version: TestCaseVersionResponse
    versions: list[TestCaseVersionResponse]


class TestCaseQueryRequest(PaginationQueryParams):
    queries: list[TestCaseQueryFilterParams]


class TestCaseQueryServiceRequest(TestCaseQueryRequest):
    user_id: int


class TestCaseCategoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: int


class TestCaseCategoryUpdateServiceRequest(TestCaseCategoryUpdateRequest):
    test_case_id: int
    user_id: int


class TestCaseForkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_version_id: int
    category_id: int


class TestCaseForkServiceRequest(TestCaseForkRequest):
    user_id: int


class TestCaseVersionDeleteServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: int
    version_id: int
    user_id: int


class TestCaseDeleteServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: int
    user_id: int


class TestCaseDeleteResponse(BaseModel):
    test_case_id: int


class TestCaseVersionDeleteResponse(BaseModel):
    test_case_id: int
    deleted_version_id: int
