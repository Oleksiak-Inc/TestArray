from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.backend.schemas.common import ActionResponse
from app.database.model.identity.users import Users
from app.backend.schemas.identity.user import UserActivationRequest
from app.database.model.security.sessions import Sessions
from app.backend.services.identity.platform_admin_audit import (
    record_platform_admin_audit,
)

class AdminService:
    def __init__(self, db: Session):
        self.db = db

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
        self.db.commit()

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
        self.db.commit()

        return ActionResponse(
            success=True,
            message=f"User {user.id} deactivated.",
        )