from pydantic import BaseModel, ConfigDict, Field

from app.backend.schemas.common import BaseSchema


class CategoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_suite_id: int
    name: str = Field(min_length=1, max_length=255)


class CategoryFilterParams(BaseSchema):
    id: int | None = None
    test_suite_id: int | None = None
    test_suite_name: str | None = None
    name: str | None = None


class CategoryResponse(BaseModel):
    id: int
    test_suite_id: int
    test_suite_name: str
    name: str
