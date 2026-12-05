from sqlalchemy import Column, Index, Integer, String, DateTime, ForeignKey, func
from app.database.base import Base
from sqlalchemy.orm import relationship

class Runs(Base):
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)

    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True, default=None)
    done_at = Column(DateTime(timezone=True), nullable=True, default=None)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    started_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    done_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    creator = relationship("Users", back_populates="created_runs", foreign_keys=[created_by])
    starter = relationship("Users", back_populates="started_runs", foreign_keys=[started_by])
    closer = relationship("Users", back_populates="completed_runs", foreign_keys=[done_by])
    project = relationship("Projects", back_populates="runs", foreign_keys=[project_id])
    executions = relationship("Executions", back_populates="run", foreign_keys="Executions.run_id")

    __table_args__ = (
        Index("run_name_idx", "name"),
        Index("run_project_idx", "project_id"),
    )