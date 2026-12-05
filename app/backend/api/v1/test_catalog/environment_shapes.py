from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.test_catalog.environment_shapes import (
    EnvironmentShapeCreateRequest,
    EnvironmentShapeDeleteRequest,
    EnvironmentShapeFilterParams,
    EnvironmentShapeQueryServiceRequest,
    EnvironmentShapeResponse,
    EnvironmentShapeUpdateRequest,
)
from app.backend.services.test_catalog.environment_shapes import (
    EnvironmentShapesService,
)
from app.database.session import get_db


router = APIRouter(tags=["environment shapes"])


@router.post(
    "/environment-shapes/query",
    response_model=list[EnvironmentShapeResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.TEST_CATALOG_READ))
    ],
)
def query_environment_shapes(
    queries: list[EnvironmentShapeFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
) -> list[EnvironmentShapeResponse]:
    return EnvironmentShapesService(db).query(
        EnvironmentShapeQueryServiceRequest(
            queries=queries,
            offset=offset,
            limit=limit,
        )
    )


@router.post(
    "/environment-shapes",
    response_model=list[EnvironmentShapeResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE))
    ],
)
def create_environment_shape(
    request: EnvironmentShapeCreateRequest,
    db: Session = Depends(get_db),
) -> list[EnvironmentShapeResponse]:
    try:
        return [EnvironmentShapesService(db).create(request)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/environment-shapes/update",
    response_model=list[EnvironmentShapeResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE))
    ],
)
def update_environment_shape(
    request: EnvironmentShapeUpdateRequest,
    db: Session = Depends(get_db),
) -> list[EnvironmentShapeResponse]:
    try:
        return [EnvironmentShapesService(db).update(request)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/environment-shapes/delete",
    response_model=list[EnvironmentShapeResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE))
    ],
)
def delete_environment_shape(
    request: EnvironmentShapeDeleteRequest,
    db: Session = Depends(get_db),
) -> list[EnvironmentShapeResponse]:
    try:
        return [EnvironmentShapesService(db).delete(request)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
