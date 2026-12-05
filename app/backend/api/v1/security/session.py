# system imports
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

# app imports
from app.backend.schemas.security.session import SessionSecret, SessionValidationResponse
from app.backend.services.security.session import SessionService
from app.database.session import get_db

router = APIRouter(
    tags=["session"],
)

def validate_session(
    request: Request,
    session_secret: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> SessionValidationResponse:
    if not session_secret:
        raise HTTPException(status_code=401, detail="Missing session secret")

    validation = SessionService(db).validate(
        session_secret=SessionSecret(session_secret=session_secret)
    )

    if not validation.response.valid:
        if not validation.response.user_id:
            print("Someone tried to use session token that does not exist")
        raise HTTPException(status_code=401, detail="Invalid session")

    request.state.session_id = validation.session_id
    return validation.response


@router.get("/sessions/current", response_model=list[SessionValidationResponse])
def validate_session_route(
    request: Request,
    response: Response,
    session_secret: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> list[SessionValidationResponse]:
    try:
        return [
            validate_session(
                request=request,
                session_secret=session_secret,
                db=db,
            )
        ]
    except HTTPException as exc:
        if exc.detail == "Invalid session":
            response.delete_cookie(key="session_secret", path="/")
        raise