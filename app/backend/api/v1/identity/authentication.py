# system imports
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

# app imports
from app.database.session import get_db
from app.utils.config import settings
from app.backend.schemas.identity.authentication import LoginRequest
from app.backend.services.identity.authentication import AuthenticationService
from app.backend.services.security.session import SessionService
from app.backend.schemas.security.session import SessionResponse, SessionSecret

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)

@router.post("/login", response_model=list[SessionResponse])
def login(
    login_data: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    login_result = AuthenticationService(db).login(
        login_data=login_data,
        user_agent=request.headers.get("user-agent"),
        ip_address=(
            request.client.host
            if request.client is not None
            else None
        ),
    )

    if not login_result:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    response.set_cookie(
        key="session_secret",
        value=login_result.secret.session_secret,
        max_age=settings.ACCESS_TOKEN_EXPIRE_SECONDS,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="lax",
        path="/",
    )
    return [login_result.info]

@router.post("/logout", response_model=list[SessionResponse])
def logout(
    response: Response,
    session_secret: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if not session_secret:
        response.delete_cookie(key="session_secret", path="/")
        raise HTTPException(status_code=401, detail="Missing session secret")

    session: SessionResponse | None = SessionService(db).revoke(
        session_secret=SessionSecret(session_secret=session_secret)
    )

    response.delete_cookie(key="session_secret", path="/")

    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    return [session]