from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.test_catalog.test_suites import (
    TestSuiteCreateRequest,
    TestSuiteCreateServiceRequest,
    TestSuiteDeleteServiceRequest,
    TestSuiteFilterParams,
    TestSuiteResponse,
    TestSuiteSummaryResponse,
)
from app.backend.services.test_catalog.test_suites import TestSuiteService
from app.backend.services.utils.project_permission_operations import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["test suite"])


@router.post("/test-suites", response_model=list[TestSuiteSummaryResponse])
def create_test_suite(
    suite_data: TestSuiteCreateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestSuiteSummaryResponse]:
    try:
        return [
            TestSuiteService(db).create(
                TestSuiteCreateServiceRequest(
                    **suite_data.model_dump(),
                    user_id=permission_check.user_id,
                )
            )
        ]
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete(
    "/test-suites/{test_suite_id}",
    response_model=list[TestSuiteSummaryResponse],
)
def delete_test_suite(
    test_suite_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestSuiteSummaryResponse]:
    try:
        return [
            TestSuiteService(db).delete(
                TestSuiteDeleteServiceRequest(
                    test_suite_id=test_suite_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/test-suites/query", response_model=list[TestSuiteResponse])
def query_test_suites(
    queries: list[TestSuiteFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[TestSuiteResponse]:
    return TestSuiteService(db).query(
        queries,
        user_id=permission_check.user_id,
        offset=offset,
        limit=limit,
    )
