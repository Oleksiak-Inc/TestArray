from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema

class GroupMemberActionRequest(BaseModel):
    user_id: int
    group_id: int


class GroupMembershipReplacementRequest(BaseModel):
    user_id: int
    group_ids: list[int]


class GroupMemberFilterParams(BaseSchema):
    user_id: list[int] | None = None
    group_id: list[int] | None = None

class GroupMemberResponse(BaseModel):
    user_id: int
    group_id: int

class GroupMemberJoinResponse(BaseModel):
    user_id: int
    first_name: str
    last_name: str
    email: str
    group_id: int
    group_name: str