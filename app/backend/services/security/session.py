from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.backend.schemas.security.session import (
    SessionRevokeResult,
    SessionResponse,
    SessionSecret,
    SessionValidationResult,
    SessionValidationResponse,
)
from app.database.model.security.sessions import Sessions
from app.database.model.identity.users import Users
from app.utils.security.session_tokens import hash_secret


class SessionService:
    def __init__(self, db: Session):
        self.db = db

    def revoke(self, session_secret: SessionSecret) -> SessionRevokeResult:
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
            return SessionRevokeResult(session=None)

        session.ended_at = now
        self.db.commit()
        self.db.refresh(session)
        return SessionRevokeResult(
            session=SessionResponse(
                user_id=session.user_id,
                created_at=session.created_at,
                ended_at=session.ended_at,
                expires_at=session.expires_at,
                user_agent=session.user_agent,
                ip_address=session.ip_address,
            )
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
