import hmac
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

if __package__ in (None, ""):
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

from app.database.model.request_events import RequestEvents
from app.database.session import SessionLocal
from app.utils.config import settings


class RequestEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    occurred_at: datetime
    method: str = Field(min_length=1, max_length=10)
    route: str = Field(min_length=1, max_length=512)
    status_code: int = Field(ge=100, le=599)
    duration_ms: float = Field(ge=0)
    session_id: int | None = Field(default=None, ge=1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.REQUEST_LOGGER_TOKEN:
        raise RuntimeError("REQUEST_LOGGER_TOKEN must be configured")
    yield


app = FastAPI(title="TestArray request logger", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Logger database unavailable",
        ) from exc
    finally:
        db.close()
    return {"status": "ok"}


@app.post("/events", status_code=status.HTTP_200_OK)
def persist_request_event(
    event: RequestEventPayload,
    logger_token: str | None = Header(default=None, alias="X-Logger-Token"),
) -> dict[str, str]:
    expected_token = settings.REQUEST_LOGGER_TOKEN
    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="Logger authentication is not configured",
        )
    if logger_token is None or not hmac.compare_digest(
        logger_token,
        expected_token,
    ):
        raise HTTPException(status_code=401, detail="Invalid logger credentials")

    started = time.perf_counter()
    db = SessionLocal()
    try:
        statement = (
            insert(RequestEvents)
            .values(
                request_id=str(event.request_id),
                occurred_at=event.occurred_at,
                method=event.method,
                route=event.route,
                status_code=event.status_code,
                duration_ms=event.duration_ms,
                logger_duration_ms=0,
                session_id=event.session_id,
            )
            .on_conflict_do_nothing(index_elements=["request_id"])
            .returning(RequestEvents.request_id)
        )
        inserted_request_id = db.execute(statement).scalar_one_or_none()
        if inserted_request_id is not None:
            logger_duration_ms = (time.perf_counter() - started) * 1000
            db.execute(
                RequestEvents.__table__.update()
                .where(RequestEvents.request_id == inserted_request_id)
                .values(logger_duration_ms=logger_duration_ms)
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Request event could not be stored",
        ) from exc
    finally:
        db.close()

    return {"request_id": str(event.request_id)}
