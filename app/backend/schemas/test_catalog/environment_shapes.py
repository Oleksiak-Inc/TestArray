from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.backend.schemas.common import PaginationQueryParams

class EnvironmentShapeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_shape: dict[str, Any]


class EnvironmentShapeUpdateRequest(EnvironmentShapeCreateRequest):
    environment_shape_id: int


class EnvironmentShapeDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_shape_id: int


class EnvironmentShapeFilterParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_shape_ids: list[int] | None = Field(default=None, min_length=1)
    environment_shape: dict[str, Any] | None = None


class EnvironmentShapeQueryRequest(PaginationQueryParams):
    model_config = ConfigDict(extra="forbid")

    queries: list[EnvironmentShapeFilterParams]


class EnvironmentShapeQueryServiceRequest(EnvironmentShapeQueryRequest):
    pass


class EnvironmentShapeResponse(BaseModel):
    id: int
    environment_shape: dict[str, Any]
