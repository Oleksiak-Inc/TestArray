from datetime import datetime, timezone
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.backend.schemas.security.session import (
    SessionResponse,
    SessionSecret,
    SessionValidationResponse,
)
from app.backend.services.utils.service import BaseOperations
from app.database.model.security.sessions import Sessions
from app.database.model.identity.users import Users
from app.utils.security.session_tokens import hash_secret


@dataclass(frozen=True)
class SessionValidationResult:
    response: SessionValidationResponse
    session_id: int | None


class SessionService(BaseOperations):
    def __init__(self, db: Session):
        super().__init__(db)

    def revoke(self, session_secret: SessionSecret) -> SessionResponse | None:
        session_hash = hash_secret(session_secret.session_secret)
        now = datetime.now(timezone.utc)
        session = (
            self.db.query(Sessions)
            .filter(
                Sessions.token == session_hash,
                Sessions.ended_at > now,
            )
            .first()
        )
        if session is None:
            return None

        session.ended_at = now
        self.commit().refresh(session)
        return SessionResponse(
            user_id=session.user_id,
            created_at=session.created_at,
            ended_at=session.ended_at,
            expires_at=session.expires_at,
            user_agent=session.user_agent,
            ip_address=session.ip_address,
        )

    def validate(
        self,
        session_secret: SessionSecret,
    ) -> SessionValidationResult:
        session_hash = hash_secret(session_secret.session_secret)
        now = datetime.now(timezone.utc)
        row = (
            self.db.query(Sessions, Users.active)
            .join(Users, Users.id == Sessions.user_id)
            .filter(Sessions.token == session_hash)
            .first()
        )
        if row is None:
            return SessionValidationResult(
                response=SessionValidationResponse(user_id=None, valid=False),
                session_id=None,
            )
        session, user_is_active = row
        if (
            session.ended_at <= now
            or session.expires_at <= now
            or not user_is_active
        ):
            return SessionValidationResult(
                response=SessionValidationResponse(
                    user_id=session.user_id,
                    valid=False,
                ),
                session_id=session.id,
            )
        return SessionValidationResult(
            response=SessionValidationResponse(
                user_id=session.user_id,
                valid=True,
            ),
            session_id=session.id,
        )
