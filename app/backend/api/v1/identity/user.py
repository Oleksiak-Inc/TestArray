# system imports
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

# app imports
from app.backend.schemas.identity.user import (
    CurrentUserResponse,
    UserCreateRequest,
    UserQueryRequest,
    UserQueryServiceRequest,
    UserResponse,
    UserSearchRequest,
    UserSearchServiceRequest,
)
from app.backend.schemas.identity.platform_authorization import UserPermissionsRequest
from app.backend.library.permissions_library import PlatformPermission
from app.backend.services.identity.user import UserService
from app.backend.api.v1.security.session import validate_session
from app.backend.schemas.security.session import SessionValidationResponse
from app.database.session import get_db
from app.database.model.identity.users import Users
from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.services.identity.platform_authorization import (
    PlatformAuthorizationService,
)

router = APIRouter(
    tags=["user"],
)

@router.post(
    "/users/query",
    response_model=list[UserResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.USER_READ))
    ],
)
def query_users(
    request: UserQueryRequest,
    db: Session = Depends(get_db),
):
    return UserService(db).query(
        UserQueryServiceRequest(
            **request.model_dump(),
        )
    )


@router.get(
    "/users/me",
    response_model=CurrentUserResponse,
)
def get_current_user(
    session: SessionValidationResponse = Depends(validate_session),
    db: Session = Depends(get_db),
) -> CurrentUserResponse:
    if session.user_id is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    user = db.query(Users).filter(Users.id == session.user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Current user not found.")
    return CurrentUserResponse(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        active=user.active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        platform_permissions=PlatformAuthorizationService(db)
        .permissions_for_user(UserPermissionsRequest(user_id=user.id))
        .permissions,
    )


@router.get(
    "/users/search",
    response_model=list[UserResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.USER_READ))
    ],
)
def search_users_by_email(
    request: UserSearchRequest = Depends(),
    db: Session = Depends(get_db),
):
    return UserService(db).search_by_email_prefix(
        UserSearchServiceRequest(
            **request.model_dump(),
        )
    )


@router.post("/users/register", response_model=list[UserResponse])
def register(
    user_data: UserCreateRequest,
    db: Session = Depends(get_db),
):
    try:
        user: UserResponse = UserService(db).create(user_create=user_data)
        return [user]
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
@router.post(
    "/users",
    response_model=list[UserResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.USER_WRITE))
    ],
)
def create_user(
    user_data: UserCreateRequest,
    db: Session = Depends(get_db),
):
    try:
        user: UserResponse = UserService(db).create(user_create=user_data)
        return [user]
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))