from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    func,
)

from app.database.base import Base


class PlatformAdminAudits(Base):
    __tablename__ = "platform_admin_audits"

    id = Column(Integer, primary_key=True)
    action = Column(String(64), nullable=False)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    before_state = Column(JSON, nullable=True)
    after_state = Column(JSON, nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("platform_admin_audit_actor_idx", "actor_user_id"),
        Index("platform_admin_audit_target_idx", "target_user_id"),
        Index("platform_admin_audit_occurred_at_idx", "occurred_at"),
    )
