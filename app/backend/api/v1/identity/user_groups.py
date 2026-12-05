# system imports
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# app imports
from app.backend.schemas.identity.user_groups import (
    UserGroupQueryRequest,
    UserGroupQueryServiceRequest,
    UserGroupResponse,
)
from app.backend.library.permissions_library import PlatformPermission
from app.backend.services.identity.user_groups import UserGroupsService
from app.database.session import get_db
from app.backend.api.v1.identity.platform_authorization import has_permission



router = APIRouter(
    tags=["user_group"],
)

@router.post(
    "/groups/query",
    response_model=list[UserGroupResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.USER_GROUP_READ))
    ],
)
def query_user_groups(
    request: UserGroupQueryRequest,
    db: Session = Depends(get_db),
):
    return UserGroupsService(db).query(
        UserGroupQueryServiceRequest(
            **request.model_dump(),
        )
    )