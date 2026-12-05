# system imports
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

# app imports
from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.user import (
    UserActivationRequest,
    UserActivationServiceRequest,
)
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.common import ActionResponse
from app.backend.services.admin import AdminService
from app.database.session import get_db

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
)


@router.post(
    "/activate",
    response_model=list[ActionResponse],
)
def activate(
    user_data: UserActivationRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.USER_ACTIVATE)
    ),
):
    try:
        response = AdminService(db).activate_user(
            user_details=UserActivationServiceRequest(
                **user_data.model_dump(),
                actor_user_id=permission_check.user_id,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]