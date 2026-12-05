from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.backend.schemas.common import BaseSchema, PaginationQueryParams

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


class UserActivationServiceRequest(UserActivationRequest):
    actor_user_id: int


class UserFilterParams(BaseSchema):
    id: int | None = None
    email: EmailStr | None = None
    first_name: str | None = None
    last_name: str | None = None
    active: bool | None = None


class UserQueryRequest(PaginationQueryParams):
    queries: list[UserFilterParams]


class UserQueryServiceRequest(UserQueryRequest):
    pass


class UserSearchRequest(PaginationQueryParams):
    email_prefix: str = Field(min_length=1, max_length=255)


class UserSearchServiceRequest(UserSearchRequest):
    pass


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