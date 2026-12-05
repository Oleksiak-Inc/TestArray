# System imports
from datetime import datetime, timedelta, timezone

# App imports
from app.backend.schemas.identity.authentication import LoginRequest
from app.backend.schemas.security.session import (
    LoginResponse,
    SessionResponse,
    SessionSecret,
)
from app.backend.services.utils.service import BaseOperations
from app.database.model.identity.users import Users
from app.database.model.security.sessions import Sessions
from app.utils.config import settings
from app.utils.security.password import PasswordHasher
from app.utils.security.session_tokens import generate_secret, hash_secret

class AuthenticationService(BaseOperations):
    def login(
        self,
        login_data: LoginRequest,
        *,
        user_agent: str | None,
        ip_address: str | None,
    ) -> LoginResponse | None:
        email = str(login_data.email).lower()
        user = self.db.query(Users).filter(Users.email == email).first()
        if not user:
            return None
        if not user.active:
            return None
        if not user.password:
            return None

        if not PasswordHasher.verify(login_data.password, user.password):
            return None

        try:
            created_at = datetime.now(timezone.utc)
            session_secret = generate_secret()
            session = Sessions(
                user_id=user.id,
                token=hash_secret(session_secret),
                created_at=created_at,
                expires_at=created_at
                + timedelta(seconds=settings.ACCESS_TOKEN_EXPIRE_SECONDS),
                ended_at=created_at
                + timedelta(seconds=settings.ACCESS_TOKEN_EXPIRE_SECONDS),
                user_agent=user_agent,
                ip_address=ip_address,
            )
            self.db.add(session)
            user.last_login_at = datetime.now(timezone.utc)
            self.commit()
        except Exception:
            self.rollback()
            raise

        return LoginResponse(
            secret=SessionSecret(session_secret=session_secret),
            info=SessionResponse(
                user_id=user.id,
                created_at=session.created_at,
                ended_at=session.ended_at,
                expires_at=session.expires_at,
                user_agent=session.user_agent,
                ip_address=session.ip_address,
            ),
        )