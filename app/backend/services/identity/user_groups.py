from sqlalchemy import and_, or_, true
from sqlalchemy.orm import Session

from app.database.model.identity.user_groups import UserGroups
from app.database.model.identity.user_group_permissions import GroupPermissions
from app.database.model.identity.platform_permissions import PlatformPermissions
from app.backend.schemas.identity.user_groups import (
    PlatformPermissionSummary,
    UserGroupQueryServiceRequest,
    UserGroupResponse,
)

class UserGroupsService:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        request: UserGroupQueryServiceRequest,
    ) -> list[UserGroupResponse]:
        queries = request.queries
        if not queries:
            return []

        alternatives = []
        for filter_request in queries:
            filters = filter_request.model_dump(exclude_none=True)
            user_id = filters.pop("user_id", None)
            conditions = [
                getattr(UserGroups, field) == value
                for field, value in filters.items()
            ]
            if user_id is not None:
                conditions.append(
                    UserGroups.members.any(user_id=user_id)
                )
            alternatives.append(and_(*conditions) if conditions else true())

        groups = (
            self.db.query(UserGroups)
            .filter(or_(*alternatives))
            .order_by(UserGroups.id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        group_permissions = (
            self.db.query(
                GroupPermissions.group_id,
                PlatformPermissions.code,
                PlatformPermissions.description,
            )
            .join(
                PlatformPermissions,
                PlatformPermissions.id == GroupPermissions.permission_id,
            )
            .filter(GroupPermissions.group_id.in_([group.id for group in groups]))
            .order_by(GroupPermissions.group_id, PlatformPermissions.code)
            .all()
            if groups
            else []
        )
        permissions_by_group: dict[int, list[PlatformPermissionSummary]] = {}
        for permission in group_permissions:
            permissions_by_group.setdefault(permission.group_id, []).append(
                PlatformPermissionSummary(
                    code=permission.code,
                    description=permission.description,
                )
            )

        return [
            UserGroupResponse(
                id=group.id,
                name=group.name,
                permissions=permissions_by_group.get(group.id, []),
            )
            for group in groups
        ]