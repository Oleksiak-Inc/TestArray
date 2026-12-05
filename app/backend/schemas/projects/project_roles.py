
from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema, PaginationQueryParams

class ProjectRoleFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None


class ProjectRoleQueryRequest(PaginationQueryParams):
    queries: list[ProjectRoleFilterParams]


class ProjectRoleQueryServiceRequest(ProjectRoleQueryRequest):
    pass


class ProjectRoleResponse(BaseModel):
    id: int
    name: str
    description: str | None = None