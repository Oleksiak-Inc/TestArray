from pydantic import BaseModel, ConfigDict

from app.backend.schemas.common import BaseSchema, PaginationQueryParams


class ProjectMemberActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: int
    user_id: int
    role_id: int


class ProjectMemberAssignmentServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actions: list[ProjectMemberActionRequest]
    requester_id: int


class ProjectMemberRolesUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: int
    user_id: int
    role_ids: list[int]


class ProjectMemberRolesUpdateServiceRequest(ProjectMemberRolesUpdateRequest):
    requester_id: int


class ProjectMemberFilterParams(BaseSchema):
    project_id: list[int] | None = None
    user_id: list[int] | None = None
    role_id: list[int] | None = None


class ProjectMemberQueryRequest(PaginationQueryParams):
    queries: list[ProjectMemberFilterParams]


class ProjectMemberQueryServiceRequest(ProjectMemberQueryRequest):
    requester_id: int


class ProjectMemberResponse(BaseModel):
    project_id: int
    user_id: int
    role_id: int


class ProjectMemberJoinResponse(ProjectMemberResponse):
    project_name: str
    user_first_name: str
    user_last_name: str
    user_email: str
    role_name: str
