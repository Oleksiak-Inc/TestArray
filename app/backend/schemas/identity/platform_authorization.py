from pydantic import BaseModel


class PlatformAuthorizationRequest(BaseModel):
    user_id: int
    permission_code: str


class PlatformAuthorizationResponse(BaseModel):
    user_id: int
    permission_code: str
    has_permission: bool