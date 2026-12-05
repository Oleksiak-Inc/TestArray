from app.database.base import Base
from sqlalchemy import Column, DateTime, Float, Index, Integer, String


class RequestEvents(Base):
    __tablename__ = "request_events"

    request_id = Column(String(36), primary_key=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    method = Column(String(10), nullable=False)
    route = Column(String(512), nullable=False)
    status_code = Column(Integer, nullable=False)
    duration_ms = Column(Float, nullable=False)
    logger_duration_ms = Column(Float, nullable=False)
    session_id = Column(Integer, nullable=True)

    __table_args__ = (
        Index("request_events_occurred_at_idx", "occurred_at"),
        Index("request_events_session_id_idx", "session_id"),
    )
