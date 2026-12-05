from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, func

from app.database.base import Base


class PlatformAdminBootstrapState(Base):
    __tablename__ = "platform_admin_bootstrap_state"

    id = Column(Integer, primary_key=True)
    completed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    target_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_platform_admin_bootstrap_state_singleton"),
    )
