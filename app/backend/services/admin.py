from datetime import datetime, timezone

from app.backend.schemas.common import ActionResponse
from app.backend.services.utils.service import BaseOperations
from app.database.model.identity.users import Users
from app.backend.schemas.identity.user import UserActivationRequest
from app.database.model.security.sessions import Sessions
from app.backend.services.identity.platform_admin_audit import (
    record_platform_admin_audit,
)
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_groups import UserGroups

class AdminService(BaseOperations):
    def activate_user(
        self,
        user_details: UserActivationRequest,
        *,
        actor_user_id: int,
    ) -> ActionResponse:

        email = str(user_details.email).lower()
        user = self.db.query(Users).filter(Users.email == email).first()

        if not user:
            raise ValueError("User not found.")

        was_active = bool(user.active)
        user.active = True
        record_platform_admin_audit(
            self.db,
            action="user_activated",
            actor_user_id=actor_user_id,
            target_user_id=user.id,
            before_state={"active": was_active},
            after_state={"active": True},
        )
        self.commit()

        return ActionResponse(
            success=True,
            message=f"User {user.id} activated.",
        )

    def deactivate_user(
        self,
        user_details: UserActivationRequest,
        *,
        actor_user_id: int,
    ) -> ActionResponse:

        email = str(user_details.email).lower()
        user = (
            self.db.query(Users)
            .filter(Users.email == email)
            .with_for_update()
            .first()
        )

        if not user:
            return ActionResponse(success=False, message="User not found.")

        was_active = bool(user.active)
        if was_active:
            super_group_id = (
                self.db.query(UserGroups.id)
                .filter(UserGroups.name == "super")
                .scalar()
            )
            is_super_admin = (
                super_group_id is not None
                and self.db.query(GroupsMembers.user_id)
                .filter(
                    GroupsMembers.user_id == user.id,
                    GroupsMembers.group_id == super_group_id,
                )
                .first()
                is not None
            )
            if is_super_admin:
                (
                    self.db.query(UserGroups.id)
                    .filter(UserGroups.id == super_group_id)
                    .with_for_update()
                    .one()
                )
                another_active_super_admin = (
                    self.db.query(Users.id)
                    .join(GroupsMembers, GroupsMembers.user_id == Users.id)
                    .filter(
                        GroupsMembers.group_id == super_group_id,
                        Users.active.is_(True),
                        Users.id != user.id,
                    )
                    .first()
                    is not None
                )
                if not another_active_super_admin:
                    raise ValueError(
                        "Cannot deactivate the last active super administrator."
                    )

        user.active = False

        now = datetime.now(timezone.utc)
        sessions = self.db.query(Sessions).filter(Sessions.user_id == user.id).all()
        for session in sessions:
            session.ended_at = now
            session.expires_at = now
        record_platform_admin_audit(
            self.db,
            action="user_deactivated",
            actor_user_id=actor_user_id,
            target_user_id=user.id,
            before_state={"active": was_active},
            after_state={"active": False},
        )
        self.commit()

        return ActionResponse(
            success=True,
            message=f"User {user.id} deactivated.",
        )