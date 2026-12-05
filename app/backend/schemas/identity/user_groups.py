from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema, PaginationQueryParams


class PlatformPermissionSummary(BaseModel):
    code: str
    description: str


class UserGroupFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None
    user_id: int | None = None
    created_by_id: int | None = None


class UserGroupQueryRequest(PaginationQueryParams):
    queries: list[UserGroupFilterParams]


class UserGroupQueryServiceRequest(UserGroupQueryRequest):
    pass


class UserGroupResponse(BaseModel):
    id: int
    name: str
    permissions: list[PlatformPermissionSummary]
