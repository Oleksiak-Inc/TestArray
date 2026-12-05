from app.database.base import Base
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func, text, Index
from sqlalchemy.orm import relationship

class TestSuites(Base):
    __tablename__ = "test_suites"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    creator = relationship(
        "Users",
        foreign_keys=[creator_id],
        back_populates="created_test_suites",
    )
    project = relationship(
        "Projects",
        foreign_keys=[project_id],
        back_populates="test_suites",
    )
    categories = relationship(
        "Categories",
        back_populates="test_suite",
        foreign_keys="Categories.test_suite_id",
        cascade="all, delete-orphan",
    )

    __table_args__ = (Index("test_suite_project_idx", "project_id"),)