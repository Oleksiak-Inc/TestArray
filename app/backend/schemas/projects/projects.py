from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema, PaginationQueryParams

class ProjectCreateRequest(BaseModel):
    name: str
    client_id: int

class ProjectCreateServiceRequest(ProjectCreateRequest):
    creator_id: int

class ProjectUpdateRequest(BaseModel):
    name: str

class ProjectFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None
    client_id: int | None = None
    creator_id: int | None = None


class ProjectQueryRequest(PaginationQueryParams):
    queries: list[ProjectFilterParams]


class ProjectQueryServiceRequest(ProjectQueryRequest):
    user_id: int


class ProjectResponse(BaseModel):
    id: int
    name: str
    client_id: int
    client_name: str
    creator_id: int

class ProjectUserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str


class ProjectUserFilterParams(BaseSchema):
    project_id: list[int] | None = None


class ProjectUserQueryRequest(PaginationQueryParams):
    queries: list[ProjectUserFilterParams]


class ProjectUserQueryServiceRequest(ProjectUserQueryRequest):
    requester_id: int