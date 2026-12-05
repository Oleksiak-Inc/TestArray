from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.test_catalog.categories import (
    CategoryCreateRequest,
    CategoryFilterParams,
    CategoryResponse,
)
from app.backend.services.test_catalog.categories import CategoryService
from app.backend.services.utils.project_permission_operations import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["category"])


@router.post(
    "/categories",
    response_model=list[CategoryResponse],
)
def create_category(
    request: list[CategoryCreateRequest] = Body(min_length=1),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[CategoryResponse]:
    try:
        return CategoryService(db).create_many(
            request,
            user_id=permission_check.user_id,
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/categories/{category_id}", response_model=list[CategoryResponse])
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[CategoryResponse]:
    try:
        return [
            CategoryService(db).delete(
                category_id,
                user_id=permission_check.user_id,
            )
        ]
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/categories/query", response_model=list[CategoryResponse])
def query_categories(
    queries: list[CategoryFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[CategoryResponse]:
    return CategoryService(db).query(
        queries,
        user_id=permission_check.user_id,
        offset=offset,
        limit=limit,
    )
