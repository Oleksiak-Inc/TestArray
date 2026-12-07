from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class ExecutionRevisions(Base):
    __tablename__ = "execution_revisions"

    id = Column(Integer, primary_key=True)
    execution_id = Column(Integer, ForeignKey("executions.id"), nullable=False)
    revision_number = Column(Integer, nullable=False)
    timeline_sequence = Column(Integer, nullable=False)
    action = Column(String(32), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    started_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    completed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    running = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    state = Column(String(255), nullable=False, server_default=text("'Not started'"))
    status_id = Column(Integer, ForeignKey("statuses.id"), nullable=True)
    actual_result = Column(Text, nullable=True)
    environment = Column(JSONB, nullable=True)
    valid = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    execution = relationship(
        "Executions",
        back_populates="revisions",
        foreign_keys=[execution_id],
    )
    creator = relationship(
        "Users",
        foreign_keys=[created_by],
        back_populates="created_execution_revisions",
    )
    assignee = relationship("Users", foreign_keys=[assigned_to])
    starter = relationship("Users", foreign_keys=[started_by])
    completer = relationship("Users", foreign_keys=[completed_by])
    status = relationship(
        "Statuses",
        back_populates="execution_revisions",
        foreign_keys=[status_id],
    )

    __table_args__ = (
        UniqueConstraint(
            "execution_id",
            "revision_number",
            name="uq_execution_revision_number",
        ),
        UniqueConstraint(
            "execution_id",
            "timeline_sequence",
            name="uq_execution_revision_timeline_sequence",
        ),
        CheckConstraint("revision_number > 0", name="ck_execution_revision_number"),
        CheckConstraint(
            "timeline_sequence > 0",
            name="ck_execution_revision_timeline_sequence",
        ),
        Index(
            "execution_revision_execution_timeline_idx",
            "execution_id",
            "timeline_sequence",
        ),
        Index(
            "execution_revision_execution_created_idx",
            "execution_id",
            "created_at",
        ),
    )
