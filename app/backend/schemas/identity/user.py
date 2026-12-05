from datetime import datetime

from pydantic import BaseModel, EmailStr

from app.backend.schemas.common import BaseSchema

class UserCreateRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str

class UserUpdateRequest(BaseModel):
    id: int
    first_name: str | None = None
    last_name: str | None = None
    active: bool | None = None

class UserPasswordUpdateRequest(BaseModel):
    id: int
    password: str

class UserActivationRequest(BaseModel):
    email: EmailStr

class UserFilterParams(BaseSchema):
    id: int | None = None
    email: EmailStr | None = None
    first_name: str | None = None
    last_name: str | None = None
    active: bool | None = None

class UserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class CurrentUserResponse(UserResponse):
    platform_permissions: list[str]