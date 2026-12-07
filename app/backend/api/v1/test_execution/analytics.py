from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.test_execution.analytics import (
    ExecutionAnalyticsQueryRequest,
    ProjectRunUserAggregateResponse,
    RunCategoryAggregateResponse,
    RunEnvironmentAggregateResponse,
)
from app.backend.services.test_execution.analytics import (
    ExecutionAnalyticsService,
)
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["execution analytics"])


@router.post(
    "/analytics/runs/{run_id}/categories/query",
    response_model=list[RunCategoryAggregateResponse],
)
def query_run_category_aggregates(
    run_id: int,
    query: ExecutionAnalyticsQueryRequest = Body(
        default=ExecutionAnalyticsQueryRequest()
    ),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
    catalog_permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[RunCategoryAggregateResponse]:
    _ = catalog_permission_check
    try:
        return ExecutionAnalyticsService(db).run_categories(
            run_id=run_id,
            user_id=permission_check.user_id,
            completed_from=query.completed_from,
            completed_to=query.completed_to,
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post(
    "/analytics/runs/{run_id}/environments/query",
    response_model=list[RunEnvironmentAggregateResponse],
)
def query_run_environment_aggregates(
    run_id: int,
    query: ExecutionAnalyticsQueryRequest = Body(
        default=ExecutionAnalyticsQueryRequest()
    ),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
    catalog_permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[RunEnvironmentAggregateResponse]:
    _ = catalog_permission_check
    try:
        return ExecutionAnalyticsService(db).run_environments(
            run_id=run_id,
            user_id=permission_check.user_id,
            completed_from=query.completed_from,
            completed_to=query.completed_to,
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post(
    "/analytics/projects/{project_id}/runs/users/query",
    response_model=list[ProjectRunUserAggregateResponse],
)
def query_project_run_user_aggregates(
    project_id: int,
    query: ExecutionAnalyticsQueryRequest = Body(
        default=ExecutionAnalyticsQueryRequest()
    ),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ProjectRunUserAggregateResponse]:
    try:
        return ExecutionAnalyticsService(db).project_runs_by_user(
            project_id=project_id,
            user_id=permission_check.user_id,
            completed_from=query.completed_from,
            completed_to=query.completed_to,
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc