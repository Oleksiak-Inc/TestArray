from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema


class PlatformPermissionSummary(BaseModel):
    code: str
    description: str


class UserGroupFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None
    user_id: int | None = None
    created_by_id: int | None = None

class UserGroupResponse(BaseModel):
    id: int
    name: str
    permissions: list[PlatformPermissionSummary]
