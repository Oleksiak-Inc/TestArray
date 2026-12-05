from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.backend.api.v1.security.session import validate_session
from app.backend.library.permissions_library import PlatformPermission
from app.database.session import get_db
from app.backend.schemas.identity.platform_authorization import PlatformAuthorizationRequest, PlatformAuthorizationResponse
from app.backend.schemas.security.session import SessionValidationResponse
from app.backend.services.identity.platform_authorization import PlatformAuthorizationService


def has_permission(
    permission: PlatformPermission,
):
    def check_permission(
        db: Session = Depends(get_db),
        session: SessionValidationResponse = Depends(validate_session),
    ) -> PlatformAuthorizationResponse:
        if session.user_id is None:
            raise HTTPException(status_code=401, detail="Invalid session")

        permission_check: PlatformAuthorizationResponse = PlatformAuthorizationService(db).has_permission(
            PlatformAuthorizationRequest(
                user_id=session.user_id,
                permission_code=permission.code,
            )
        )

        if not permission_check.has_permission:
            raise HTTPException(status_code=403, detail="User does not have the required permission.")

        return permission_check

    return check_permission