from sqlalchemy.orm import Session

from app.backend.schemas.identity.platform_authorization import (
    PlatformAuthorizationRequest,
    PlatformAuthorizationResponse,
    UserPermissionsRequest,
    UserPermissionsResponse,
)
from app.database.model.identity.platform_permissions import PlatformPermissions
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_group_permissions import GroupPermissions


class PlatformAuthorizationService:
    def __init__(self, db: Session):
        self.db = db

    def permissions_for_user(
        self,
        request: UserPermissionsRequest,
    ) -> UserPermissionsResponse:
        permissions = [
            code
            for (code,) in (
                self.db.query(PlatformPermissions.code)
                .join(
                    GroupPermissions,
                    GroupPermissions.permission_id == PlatformPermissions.id,
                )
                .join(
                    GroupsMembers,
                    GroupsMembers.group_id == GroupPermissions.group_id,
                )
                .filter(GroupsMembers.user_id == request.user_id)
                .distinct()
                .order_by(PlatformPermissions.code)
                .all()
            )
        ]
        return UserPermissionsResponse(permissions=permissions)

    def has_permission(
        self, authorization_request: PlatformAuthorizationRequest
    ) -> PlatformAuthorizationResponse:
        permission = (
            self.db.query(PlatformPermissions.id)
            .join(
                GroupPermissions,
                GroupPermissions.permission_id == PlatformPermissions.id,
            )
            .join(
                GroupsMembers,
                GroupsMembers.group_id == GroupPermissions.group_id,
            )
            .filter(
                GroupsMembers.user_id == authorization_request.user_id,
                PlatformPermissions.code == authorization_request.permission_code,
            )
            .first()
        )

        return PlatformAuthorizationResponse(
            user_id=authorization_request.user_id,
            permission_code=authorization_request.permission_code,
            has_permission=permission is not None,
        )