# system imports
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# app imports
from app.database.session import get_db
from app.backend.schemas.projects.clients import (
    ClientCreateRequest,
    ClientCreateServiceRequest,
    ClientFilterParams,
    ClientResponse,
    ClientUpdateRequest,
)
from app.backend.services.projects.clients import ClientService

from app.backend.schemas.identity.platform_authorization import PlatformAuthorizationResponse
from app.backend.api.v1.identity.platform_authorization import has_permission
from app.backend.library.permissions_library import PlatformPermission


router = APIRouter(
    tags=["client"]
)

@router.post("/clients", response_model=list[ClientResponse])
def client_create(
    client_data: ClientCreateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.CLIENT_WRITE)
    ),
):
    try:
        service_request = ClientCreateServiceRequest(
            **client_data.model_dump(),
            creator_id=permission_check.user_id,
        )
        return [ClientService(db).create(client_data=service_request)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/clients/query", response_model=list[ClientResponse])
def query_clients(
    queries: list[ClientFilterParams],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, gt=0, le=500),
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.CLIENT_PROJECT_READ)
    ),
):
    return ClientService(db).query(
        queries,
        user_id=permission_check.user_id,
        offset=offset,
        limit=limit,
    )


@router.put("/clients/{client_id}", response_model=list[ClientResponse])
def client_update_by_id(
    client_id: int,
    client_data: ClientUpdateRequest,
    db: Session = Depends(get_db),
    permission_check: PlatformAuthorizationResponse = Depends(
        has_permission(permission=PlatformPermission.CLIENT_WRITE)
    ),
):
    if client_data.id != client_id:
        raise HTTPException(status_code=400, detail="Client ID in path must match request body.")
    try:
        return [ClientService(db).update(client_data=client_data)]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
