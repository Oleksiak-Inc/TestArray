from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.backend.schemas.common import BaseSchema, PaginationQueryParams
from app.backend.schemas.test_catalog.statuses import (
    StatusCreateRequest,
    StatusResponse,
)


class StatusSetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    statuses: list[StatusCreateRequest] = Field(min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Status-set name cannot be empty.")
        return value


class StatusSetFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None


class StatusSetQueryRequest(PaginationQueryParams):
    queries: list[StatusSetFilterParams]


class StatusSetQueryServiceRequest(StatusSetQueryRequest):
    pass


class StatusSetResponse(BaseSchema):
    id: int
    name: str
    statuses: list[StatusResponse]
