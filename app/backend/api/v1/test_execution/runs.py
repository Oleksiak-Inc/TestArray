import csv
import io
import json
from datetime import datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission
from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.schemas.test_execution.runs import (
    ExecutionFilterOptionsRequest,
    ExecutionFilterOptionsResponse,
    ExecutionFilterOptionsServiceRequest,
    ExecutionPageRequest,
    ExecutionPageResponse,
    ExecutionPageServiceRequest,
    ExecutionRefreshRequest,
    ExecutionRefreshResponse,
    ExecutionRefreshServiceRequest,
    ExecutionAssignmentRequest,
    ExecutionAssignmentResponse,
    ExecutionAssignmentServiceRequest,
    ExecutionAttachmentDownloadServiceRequest,
    ExecutionAttachmentResponse,
    ExecutionAttachmentUploadServiceRequest,
    ExecutionAttachmentsQueryRequest,
    ExecutionAttachmentsQueryServiceRequest,
    ExecutionCompleteResponse,
    ExecutionCompleteServiceRequest,
    ExecutionCSVExportRequest,
    ExecutionGetRequest,
    ExecutionGetResponse,
    ExecutionGetManyServiceRequest,
    ExecutionGetServiceRequest,
    ExecutionHistoryQueryRequest,
    ExecutionHistoryQueryServiceRequest,
    ExecutionHistoryResponse,
    ExecutionInvalidateRequest,
    ExecutionInvalidateResponse,
    ExecutionInvalidateServiceRequest,
    ExecutionPauseRequest,
    ExecutionPauseServiceRequest,
    ExecutionResumeRequest,
    ExecutionResumeServiceRequest,
    ExecutionStartResponse,
    ExecutionStartServiceRequest,
    ExecutionStateTransitionResponse,
    ExecutionUpdateRequest,
    ExecutionUpdateResponse,
    ExecutionUpdateServiceRequest,
    RunCreateRequest,
    RunCreateResponse,
    RunCreateServiceRequest,
    RunDoneResponse,
    RunDoneServiceRequest,
    RunPopulateRequest,
    RunPopulateResponse,
    RunPopulateServiceRequest,
    RunQueryRequest,
    RunQueryServiceRequest,
    RunResponse,
    RunStartServiceRequest,
    RunTestCaseVersionResponse,
    RunWithExecutionsQueryRequest,
    RunWithExecutionsQueryServiceRequest,
    RunWithExecutionsResponse,
)
from app.backend.services.test_execution.executions import (
    AttachmentTooLargeError,
    ExecutionService,
)
from app.backend.services.test_execution.runs import RunService
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
)
from app.database.session import get_db


router = APIRouter(tags=["test execution"])


@router.post(
    "/executions/get",
    response_model=list[ExecutionGetResponse],
)
def get_execution(
    request: ExecutionGetRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionGetResponse]:
    return ExecutionService(db).get(
        ExecutionGetServiceRequest(
            **request.model_dump(),
            user_id=permission_check.user_id,
        )
    )


@router.post(
    "/executions/export/csv",
    response_class=Response,
    responses={
        200: {
            "content": {
                "text/csv": {
                    "schema": {"type": "string"},
                }
            }
        }
    },
)
def export_executions_csv(
    request: ExecutionCSVExportRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> Response:
    execution_ids = request.execution_ids
    if request.run_id is not None:
        try:
            execution_ids = RunService(db).execution_ids_for_export(
                request.run_id,
                permission_check.user_id,
            )
        except ProjectPermissionDenied as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    if execution_ids is None:
        raise HTTPException(status_code=400, detail="No export target was provided.")
    execution_service = ExecutionService(db)
    executions = []
    for offset in range(0, len(execution_ids), 500):
        executions.extend(
            execution_service.get_many(
                ExecutionGetManyServiceRequest(
                    execution_ids=execution_ids[offset : offset + 500],
                    user_id=permission_check.user_id,
                )
            )
        )
    if len(executions) != len(execution_ids):
        raise HTTPException(
            status_code=404,
            detail="One or more executions do not exist or are not accessible.",
        )

    execution_fieldnames = [
        fieldname
        for fieldname in ExecutionGetResponse.model_fields
        if fieldname != "test_case_version"
    ]
    excluded_test_case_fields = {
        "created_by",
        "status_set_id",
        "environment_shape",
        "release_ready",
        "parent_version_id",
        "copied_from_version_id",
        "created_at",
        "statuses",
    }
    test_case_fieldnames = [
        "test_case_id",
        *[
            f"test_case_{fieldname}"
            for fieldname in RunTestCaseVersionResponse.model_fields
            if fieldname not in {"id", "test_case_id"}
            and fieldname not in excluded_test_case_fields
        ],
    ]
    fieldnames = [*execution_fieldnames, *test_case_fieldnames]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for execution in executions:
        row = execution.model_dump(mode="json")
        test_case = row.pop("test_case_version") or {}
        csv_row = {
            fieldname: (
                json.dumps(row[fieldname], ensure_ascii=False)
                if isinstance(row[fieldname], (dict, list))
                else row[fieldname]
            )
            for fieldname in execution_fieldnames
        }
        csv_row["test_case_id"] = test_case.get("test_case_id")
        for fieldname in RunTestCaseVersionResponse.model_fields:
            if (
                fieldname in {"id", "test_case_id"}
                or fieldname in excluded_test_case_fields
            ):
                continue
            value = test_case.get(fieldname)
            csv_row[f"test_case_{fieldname}"] = (
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (dict, list))
                else value
            )
        writer.writerow(csv_row)

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                'attachment; filename="executions-'
                f'{datetime.now().strftime("%y%m%d%H%M%S")}.csv"'
            )
        },
    )


@router.post(
    "/executions/{execution_id}/start",
    response_model=list[ExecutionStartResponse],
)
def start_execution(
    execution_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionStartResponse]:
    try:
        response = ExecutionService(db).start_execution(
            ExecutionStartServiceRequest(
                execution_id=execution_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/{execution_id}/pause",
    response_model=list[ExecutionStateTransitionResponse],
)
def pause_execution(
    execution_id: int,
    request: ExecutionPauseRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionStateTransitionResponse]:
    try:
        response = ExecutionService(db).pause_execution(
            ExecutionPauseServiceRequest(
                execution_id=execution_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/{execution_id}/resume",
    response_model=list[ExecutionStateTransitionResponse],
)
def resume_execution(
    execution_id: int,
    request: ExecutionResumeRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionStateTransitionResponse]:
    try:
        response = ExecutionService(db).resume_execution(
            ExecutionResumeServiceRequest(
                execution_id=execution_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/{execution_id}/complete",
    response_model=list[ExecutionCompleteResponse],
)
def complete_execution(
    execution_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionCompleteResponse]:
    try:
        response = ExecutionService(db).complete_execution(
            ExecutionCompleteServiceRequest(
                execution_id=execution_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/history/query",
    response_model=list[ExecutionHistoryResponse],
)
def query_execution_history(
    request: ExecutionHistoryQueryRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionHistoryResponse]:
    try:
        return ExecutionService(db).history(
            ExecutionHistoryQueryServiceRequest(
                **request.model_dump(),
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post(
    "/executions/update",
    response_model=list[ExecutionUpdateResponse],
)
def update_execution(
    request: ExecutionUpdateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionUpdateResponse]:
    try:
        response = ExecutionService(db).update_execution(
            ExecutionUpdateServiceRequest(
                **request.model_dump(exclude_unset=True),
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/assign",
    response_model=list[ExecutionAssignmentResponse],
)
def assign_executions(
    request: ExecutionAssignmentRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionAssignmentResponse]:
    try:
        return ExecutionService(db).assign_executions(
            ExecutionAssignmentServiceRequest(
                **request.model_dump(),
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/executions/invalidate",
    response_model=list[ExecutionInvalidateResponse],
)
def invalidate_execution(
    request: ExecutionInvalidateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionInvalidateResponse]:
    try:
        response = ExecutionService(db).invalidate_execution(
            ExecutionInvalidateServiceRequest(
                **request.model_dump(),
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/{execution_id}/attachments",
    response_model=list[ExecutionAttachmentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def attach_execution_file(
    execution_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_WRITE)
    ),
) -> list[ExecutionAttachmentResponse]:
    try:
        response = await ExecutionService(db).attach(
            ExecutionAttachmentUploadServiceRequest(
                execution_id=execution_id,
                user_id=permission_check.user_id,
                file=file,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AttachmentTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/executions/attachments/query",
    response_model=list[ExecutionAttachmentResponse],
)
def get_execution_attachments(
    request: ExecutionAttachmentsQueryRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionAttachmentResponse]:
    return ExecutionService(db).get_attachments(
        ExecutionAttachmentsQueryServiceRequest(
            **request.model_dump(),
            user_id=permission_check.user_id,
        )
    )


@router.get(
    "/executions/attachments/{attachment_id}/download",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            }
        }
    },
)
def download_execution_attachment(
    attachment_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> FileResponse:
    try:
        attachment = ExecutionService(db).download_attachment(
            ExecutionAttachmentDownloadServiceRequest(
                attachment_id=attachment_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return FileResponse(
        path=attachment.file_path,
        filename=attachment.filename,
    )


@router.post("/runs/query", response_model=list[RunResponse])
def query_runs(
    request: RunQueryRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[RunResponse]:
    return RunService(db).query(
        RunQueryServiceRequest(
            **request.model_dump(),
            user_id=permission_check.user_id,
        )
    )


@router.post(
    "/runs/with-executions/query",
    response_model=list[RunWithExecutionsResponse],
)
def query_runs_with_executions(
    request: RunWithExecutionsQueryRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[RunWithExecutionsResponse]:
    return RunService(db).query_with_executions(
        RunWithExecutionsQueryServiceRequest(
            **request.model_dump(),
            user_id=permission_check.user_id,
        )
    )


@router.post(
    "/runs/{run_id}/execution-filters/query",
    response_model=list[ExecutionFilterOptionsResponse],
)
def query_execution_filter_options(
    run_id: int,
    request: ExecutionFilterOptionsRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionFilterOptionsResponse]:
    try:
        response = RunService(db).execution_filter_options(
            ExecutionFilterOptionsServiceRequest(
                **request.model_dump(),
                run_id=run_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [response]


@router.post(
    "/runs/{run_id}/executions/query",
    response_model=list[ExecutionPageResponse],
)
def query_execution_page(
    run_id: int,
    request: ExecutionPageRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionPageResponse]:
    try:
        response = RunService(db).query_execution_page(
            ExecutionPageServiceRequest(
                **request.model_dump(),
                run_id=run_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/runs/{run_id}/executions/refresh",
    response_model=list[ExecutionRefreshResponse],
)
def refresh_execution_page(
    run_id: int,
    request: ExecutionRefreshRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_READ)
    ),
) -> list[ExecutionRefreshResponse]:
    try:
        response = RunService(db).refresh_execution_rows(
            ExecutionRefreshServiceRequest(
                **request.model_dump(),
                run_id=run_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [response]


@router.post("/runs", response_model=list[RunCreateResponse])
def create_run(
    request: RunCreateRequest,
    db: Session = Depends(get_db),
    setup_permission: PlatformAuthorizationResponse = Depends(
        has_permission(
            permission=PlatformPermission.TEST_EXECUTION_SETUP_WRITE
        )
    ),
    catalog_permission: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[RunCreateResponse]:
    if setup_permission.user_id != catalog_permission.user_id:
        raise HTTPException(status_code=401, detail="Invalid session")

    try:
        response = RunService(db).create(
            RunCreateServiceRequest(
                **request.model_dump(),
                user_id=setup_permission.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/runs/populate",
    response_model=list[RunPopulateResponse],
)
def populate_run(
    request: RunPopulateRequest,
    db: Session = Depends(get_db),
    setup_permission: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_EXECUTION_SETUP_WRITE)
    ),
    catalog_permission: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.TEST_CATALOG_READ)
    ),
) -> list[RunPopulateResponse]:
    if setup_permission.user_id != catalog_permission.user_id:
        raise HTTPException(status_code=401, detail="Invalid session")
    try:
        response = RunService(db).populate(
            RunPopulateServiceRequest(
                **request.model_dump(),
                user_id=setup_permission.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/runs/{run_id}/start",
    response_model=list[RunResponse],
)
def start_run(
    run_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(
            permission=PlatformPermission.TEST_EXECUTION_SETUP_WRITE
        )
    ),
) -> list[RunResponse]:
    try:
        response = RunService(db).start(
            RunStartServiceRequest(
                run_id=run_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]


@router.post(
    "/runs/{run_id}/done",
    response_model=list[RunDoneResponse],
)
def done_run(
    run_id: int,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(
            permission=PlatformPermission.TEST_EXECUTION_SETUP_WRITE
        )
    ),
) -> list[RunDoneResponse]:
    try:
        response = RunService(db).done(
            RunDoneServiceRequest(
                run_id=run_id,
                user_id=permission_check.user_id,
            )
        )
    except ProjectPermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [response]
