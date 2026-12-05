from pydantic import BaseModel
from datetime import datetime

class SessionResponse(BaseModel):
    user_id: int
    created_at: datetime
    ended_at: datetime
    expires_at: datetime
    user_agent: str | None = None
    ip_address: str | None = None

class SessionSecret(BaseModel):
    session_secret: str

class LoginResponse(BaseModel):
    secret: SessionSecret
    info: SessionResponse

class SessionValidationResponse(BaseModel):
    user_id: int | None = None
    valid: bool


class SessionValidationResult(BaseModel):
    response: SessionValidationResponse
    session_id: int | None


class SessionRevokeResult(BaseModel):
    session: SessionResponse | None