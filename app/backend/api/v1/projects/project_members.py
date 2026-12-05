from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.projects.project_members import (
    ProjectMemberActionRequest,
    ProjectMemberAssignmentServiceRequest,
    ProjectMemberFilterParams,
    ProjectMemberJoinResponse,
    ProjectMemberResponse,
    ProjectMemberRolesUpdateRequest,
    ProjectMemberRolesUpdateServiceRequest,
)
from app.backend.schemas.projects.project_roles import (
    ProjectRoleFilterParams,
    ProjectRoleResponse,
)
from app.backend.services.projects.project_members import ProjectMembersService
from app.backend.services.projects.project_roles import ProjectRoleService
from app.backend.services.utils.project_permission_operations import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["project_member"])


@router.post(
    "/project-roles/query",
    response_model=list[ProjectRoleResponse],
)
def query_project_roles(
    queries: list[ProjectRoleFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    _: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_MEMBERS_READ)
    ),
) -> list[ProjectRoleResponse]:
    return ProjectRoleService(db).query(
        queries,
        offset=offset,
        limit=limit,
    )


@router.post(
    "/project-memberships/query",
    response_model=list[ProjectMemberJoinResponse],
)
def query_project_memberships(
    queries: list[ProjectMemberFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_MEMBERS_READ)
    ),
) -> list[ProjectMemberJoinResponse]:
    return ProjectMembersService(db).query(
        queries,
        requester_id=permission_check.user_id,
        offset=offset,
        limit=limit,
    )


@router.post(
    "/project-memberships",
    response_model=list[ProjectMemberResponse],
)
def assign_users_to_project_memberships(
    actions: list[ProjectMemberActionRequest],
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_MEMBERS_WRITE)
    ),
) -> list[ProjectMemberResponse]:
    request = ProjectMemberAssignmentServiceRequest(
        actions=actions,
        requester_id=permission_check.user_id,
    )
    try:
        return ProjectMembersService(db).assign_users(request)
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put(
    "/project-memberships/roles",
    response_model=list[ProjectMemberResponse],
)
def replace_project_member_roles(
    request_data: ProjectMemberRolesUpdateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_MEMBERS_WRITE)
    ),
) -> list[ProjectMemberResponse]:
    request = ProjectMemberRolesUpdateServiceRequest(
        **request_data.model_dump(),
        requester_id=permission_check.user_id,
    )
    try:
        return ProjectMembersService(db).replace_user_roles(request)
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
