from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.schemas.projects.projects import (
    ProjectCreateRequest,
    ProjectCreateServiceRequest,
    ProjectFilterParams,
    ProjectResponse,
    ProjectUserFilterParams,
    ProjectUserResponse,
)
from app.backend.services.projects.projects import ProjectService
from app.database.session import get_db

from app.backend.schemas.identity.platform_authorization import PlatformAuthorizationResponse
from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.services.utils.project_permission_operations import (
    ProjectPermissionDenied,
)


router = APIRouter(tags=["project"])


@router.post("/projects", response_model=list[ProjectResponse])
def create_project(
    project_data: ProjectCreateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_WRITE)
    ),
):
    try:
        service_request = ProjectCreateServiceRequest(
            **project_data.model_dump(),
            creator_id=permission_check.user_id,
        )
        
        return [ProjectService(db).create(project_create_request=service_request)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/query", response_model=list[ProjectResponse])
def query_projects(
    queries: list[ProjectFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.CLIENT_PROJECT_READ)
    ),
):
    try:
        return ProjectService(db).query(
            queries,
            user_id=permission_check.user_id,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/project-users/query",
    response_model=list[ProjectUserResponse],
)
def query_project_users(
    queries: list[ProjectUserFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.PROJECT_MEMBERS_READ)
    ),
) -> list[ProjectUserResponse]:
    try:
        return ProjectService(db).query_users(
            queries,
            requester_id=permission_check.user_id,
            offset=offset,
            limit=limit,
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    