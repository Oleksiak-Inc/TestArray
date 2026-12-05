# system imports
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# project imports
from app.backend.schemas.identity.user_group_members import (
    GroupMemberActionRequest,
    GroupMemberFilterParams,
    GroupMemberJoinResponse,
    GroupMembershipReplacementRequest,
    GroupMemberResponse,
)
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.library.permissions_library import PlatformPermission
from app.backend.services.identity.user_group_members import UserGroupMembersService
from app.database.session import get_db
from app.backend.api.v1.identity.platform_authorization import has_permission



router = APIRouter(
    tags=["user_group_members"],
)

@router.post(
    "/group-memberships",
    response_model=list[GroupMemberResponse],
)
def assign_users_to_groups(
    actions: list[GroupMemberActionRequest],
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.USER_GROUP_MEMBERS_WRITE)
    ),
):
    try:
        assigned_groups: list[GroupMemberResponse] = UserGroupMembersService(db).assign(
            actions,
            actor_user_id=permission_check.user_id,
        )
        return assigned_groups
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete(
    "/group-memberships",
    response_model=list[GroupMemberResponse],
)
def remove_users_from_groups(
    actions: list[GroupMemberActionRequest],
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.USER_GROUP_MEMBERS_WRITE)
    ),
):
    try:
        removed_groups: list[GroupMemberResponse] = UserGroupMembersService(db).remove(
            actions,
            actor_user_id=permission_check.user_id,
        )
        return removed_groups
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put(
    "/group-memberships",
    response_model=list[GroupMemberResponse],
)
def replace_user_groups(
    request: GroupMembershipReplacementRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.USER_GROUP_MEMBERS_WRITE)
    ),
):
    try:
        return UserGroupMembersService(db).replace_user_groups(
            request.user_id,
            request.group_ids,
            actor_user_id=permission_check.user_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/group-memberships/query",
    response_model=list[GroupMemberJoinResponse],
    dependencies=[
        Depends(
            has_permission(
                permission=PlatformPermission.USER_GROUP_MEMBERS_READ
            )
        )
    ],
)
def query_group_members(
    queries: list[GroupMemberFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
):
    return UserGroupMembersService(db).query(
        queries,
        offset=offset,
        limit=limit,
    )