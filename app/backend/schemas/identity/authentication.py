from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginServiceRequest(LoginRequest):
    user_agent: str | None = None
    ip_address: str | None = None
