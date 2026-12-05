from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    Integer,
    text,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


class Executions(Base):
    __tablename__ = "executions"

    id = Column(Integer, primary_key=True)
    timeline_sequence = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    run_id = Column(Integer, ForeignKey("runs.id"), nullable=False)
    test_case_version_id = Column(
        Integer,
        ForeignKey("test_case_versions.id"),
        nullable=False,
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    run = relationship("Runs", back_populates="executions", foreign_keys=[run_id])
    test_case_version = relationship(
        "TestCaseVersions",
        back_populates="executions",
        foreign_keys=[test_case_version_id],
    )
    creator = relationship(
        "Users",
        foreign_keys=[created_by],
        back_populates="created_executions",
    )
    revisions = relationship(
        "ExecutionRevisions",
        back_populates="execution",
        foreign_keys="ExecutionRevisions.execution_id",
        order_by="ExecutionRevisions.revision_number",
    )
    attachments = relationship(
        "Attachments",
        back_populates="execution",
        foreign_keys="Attachments.execution_id",
    )
    source_relationships = relationship(
        "ExecutionRelationships",
        foreign_keys="ExecutionRelationships.execution_id",
        back_populates="execution",
    )
    target_relationships = relationship(
        "ExecutionRelationships",
        foreign_keys="ExecutionRelationships.related_execution_id",
        back_populates="related_execution",
    )

    __table_args__ = (
        Index("execution_run_idx", "run_id"),
        Index("execution_test_case_version_idx", "test_case_version_id"),
    )
