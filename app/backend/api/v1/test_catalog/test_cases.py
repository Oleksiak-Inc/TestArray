from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.test_catalog.test_case_versions import (
    TestCaseRollbackRequest,
    TestCaseRollbackServiceRequest,
    TestCaseVersionResponse,
    TestCaseVersionUpdateRequest,
    TestCaseVersionUpdateServiceRequest,
)
from app.backend.schemas.test_catalog.test_cases import (
    TestCaseCategoryUpdateRequest,
    TestCaseCategoryUpdateServiceRequest,
    TestCaseCreateRequest,
    TestCaseCreateServiceRequest,
    TestCaseDeleteResponse,
    TestCaseDeleteServiceRequest,
    TestCaseForkRequest,
    TestCaseForkServiceRequest,
    TestCaseQueryFilterParams,
    TestCaseQueryResponse,
    TestCaseVersionDeleteServiceRequest,
    TestCaseVersionDeleteResponse,
)
from app.backend.services.test_catalog.test_cases import TestCaseService
from app.backend.services.utils.project_permission_operations import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["test case"])


def raise_catalog_error(exc: Exception) -> NoReturn:
    if isinstance(exc, ProjectPermissionDenied):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.post("/test-cases", response_model=list[TestCaseQueryResponse])
def create_test_case(
    request: TestCaseCreateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseQueryResponse]:
    try:
        return [
            TestCaseService(db).create(
                TestCaseCreateServiceRequest(
                    **request.model_dump(),
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.post("/test-cases/fork", response_model=list[TestCaseQueryResponse])
def fork_test_case(
    request: TestCaseForkRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseQueryResponse]:
    try:
        return [
            TestCaseService(db).fork(
                TestCaseForkServiceRequest(
                    **request.model_dump(),
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.post(
    "/test-cases/query",
    response_model=list[TestCaseQueryResponse],
)
def query_test_cases(
    queries: list[TestCaseQueryFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[TestCaseQueryResponse]:
    return TestCaseService(db).query(
        queries,
        user_id=permission_check.user_id,
        offset=offset,
        limit=limit,
    )


@router.post(
    "/test-cases/{test_case_id}/category",
    response_model=list[TestCaseQueryResponse],
)
def update_test_case_category(
    test_case_id: int,
    request: TestCaseCategoryUpdateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseQueryResponse]:
    try:
        return [
            TestCaseService(db).update_category(
                TestCaseCategoryUpdateServiceRequest(
                    **request.model_dump(),
                    test_case_id=test_case_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.post(
    "/test-cases/{test_case_id}/versions",
    response_model=list[TestCaseVersionResponse],
)
def edit_test_case_version(
    test_case_id: int,
    version_data: TestCaseVersionUpdateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseVersionResponse]:
    try:
        return [
            TestCaseService(db).edit_version(
                TestCaseVersionUpdateServiceRequest(
                    **version_data.model_dump(exclude_unset=True),
                    test_case_id=test_case_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.post(
    "/test-cases/{test_case_id}/rollback",
    response_model=list[TestCaseVersionResponse],
)
def rollback_test_case(
    test_case_id: int,
    request: TestCaseRollbackRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseVersionResponse]:
    try:
        return [
            TestCaseService(db).rollback(
                TestCaseRollbackServiceRequest(
                    **request.model_dump(),
                    test_case_id=test_case_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.delete(
    "/test-cases/{test_case_id}/versions/{version_id}",
    response_model=list[TestCaseVersionDeleteResponse],
)
def delete_test_case_version(
    test_case_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseVersionDeleteResponse]:
    try:
        return [
            TestCaseService(db).delete_version(
                TestCaseVersionDeleteServiceRequest(
                    test_case_id=test_case_id,
                    version_id=version_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)


@router.delete(
    "/test-cases/{test_case_id}",
    response_model=list[TestCaseDeleteResponse],
)
def delete_test_case(
    test_case_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_WRITE)
    ),
) -> list[TestCaseDeleteResponse]:
    try:
        return [
            TestCaseService(db).delete(
                TestCaseDeleteServiceRequest(
                    test_case_id=test_case_id,
                    user_id=permission_check.user_id,
                )
            )
        ]
    except (ProjectPermissionDenied, ValueError) as exc:
        raise_catalog_error(exc)
