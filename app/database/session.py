from sqlalchemy.orm import sessionmaker, Session
from app.database.engine import engine
from typing import Generator

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]: # type: ignore
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Compatibility alias used by tests and startup code.
Session = SessionLocal