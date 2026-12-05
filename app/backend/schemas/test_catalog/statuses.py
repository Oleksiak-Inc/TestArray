from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.backend.schemas.common import BaseSchema


class StatusCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    background_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
    detail_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Status name cannot be empty.")
        return value


class StatusPopulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_set_id: int
    statuses: list[StatusCreateRequest] = Field(min_length=1)


class StatusActionResponse(BaseSchema):
    status_set_id: int
    status_set_name: str
    status_id: int
    status_name: str
    status_description: str | None = None
    background_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
    detail_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )


class StatusResponse(BaseSchema):
    id: int
    name: str
    description: str | None = None
    background_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
    detail_color: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
