from typing import Any

from pydantic import BaseModel, ConfigDict, Field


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


class EnvironmentShapeQueryServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[EnvironmentShapeFilterParams]
    offset: int = Field(ge=0)
    limit: int = Field(gt=0, le=500)


class EnvironmentShapeResponse(BaseModel):
    id: int
    environment_shape: dict[str, Any]
