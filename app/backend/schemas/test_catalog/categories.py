from pydantic import BaseModel, ConfigDict, Field

from app.backend.schemas.common import BaseSchema, PaginationQueryParams


class CategoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_suite_id: int
    name: str = Field(min_length=1, max_length=255)


class CategoryFilterParams(BaseSchema):
    id: int | None = None
    test_suite_id: int | None = None
    test_suite_name: str | None = None
    name: str | None = None


class CategoryCreateManyServiceRequest(BaseModel):
    requests: list[CategoryCreateRequest]
    user_id: int

class CategoryQueryRequest(PaginationQueryParams):
    queries: list[CategoryFilterParams]


class CategoryQueryServiceRequest(CategoryQueryRequest):
    user_id: int

class CategoryDeleteServiceRequest(BaseModel):
    category_id: int
    user_id: int


class CategoryResponse(BaseModel):
    id: int
    test_suite_id: int
    test_suite_name: str
    name: str
