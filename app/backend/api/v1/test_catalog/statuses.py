from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.api.v1.security.session import validate_session
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.security.session import SessionValidationResponse
from app.backend.schemas.test_catalog.statuses import (
    StatusActionResponse,
    StatusPopulateRequest,
)
from app.backend.schemas.test_catalog.status_sets import (
    StatusSetCreateRequest,
    StatusSetFilterParams,
    StatusSetResponse,
)
from app.backend.services.test_catalog.statuses import StatusesService
from app.database.session import get_db


router = APIRouter(tags=["status set"])


@router.post(
    "/status-sets/query",
    response_model=list[StatusSetResponse],
    dependencies=[
        Depends(has_permission(permission=PlatformPermission.TEST_CATALOG_READ))
    ],
)
def query_status_sets(
    queries: list[StatusSetFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
) -> list[StatusSetResponse]:
    return StatusesService(db).query(
        queries,
        offset=offset,
        limit=limit,
    )


@router.post("/status-sets", response_model=list[StatusActionResponse])
def create_status_set(
    status_set_data: StatusSetCreateRequest,
    db: Session = Depends(get_db),
    session: SessionValidationResponse = Depends(validate_session),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[StatusActionResponse]:
    if session.user_id is None:
        raise HTTPException(status_code=401, detail="Invalid session")

    try:
        return StatusesService(db).create(status_set_data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/status-sets/populate", response_model=list[StatusActionResponse])
def populate_status_set(
    status_data: StatusPopulateRequest,
    db: Session = Depends(get_db),
    session: SessionValidationResponse = Depends(validate_session),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[StatusActionResponse]:
    if session.user_id is None:
        raise HTTPException(status_code=401, detail="Invalid session")

    try:
        return StatusesService(db).populate(status_data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

