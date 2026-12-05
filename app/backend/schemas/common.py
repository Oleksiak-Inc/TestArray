from pydantic import BaseModel, ConfigDict, Field



class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class ActionResponse(BaseModel):
    success: bool
    message: str

class PaginationQueryParams(BaseSchema):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, gt=0, le=500)