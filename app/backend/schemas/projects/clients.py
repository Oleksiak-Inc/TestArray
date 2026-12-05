from pydantic import BaseModel, ConfigDict

from app.backend.schemas.common import BaseSchema
from app.backend.schemas.projects.projects import ProjectResponse

class ClientCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    project_name: str | None = None

class ClientCreateServiceRequest(BaseModel):
    name: str
    project_name: str | None = None
    creator_id: int

class ClientFilterParams(BaseSchema):
    id: int | None = None
    name: str | None = None

class ClientUpdateRequest(BaseModel):
    id: int
    name: str

class ClientResponse(BaseModel):
    id: int
    name: str
    project: ProjectResponse | None = None