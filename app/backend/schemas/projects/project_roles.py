
from pydantic import BaseModel

from app.backend.schemas.common import BaseSchema

class ProjectRoleFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None

class ProjectRoleResponse(BaseModel):
    id: int
    name: str
    description: str | None = None