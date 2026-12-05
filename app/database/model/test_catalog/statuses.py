from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from app.database.base import Base
from sqlalchemy.orm import relationship


class Statuses(Base):
    __tablename__ = "statuses"

    id = Column(Integer, primary_key=True)
    status_set_id = Column(Integer, ForeignKey("status_sets.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    background_color = Column(String(7), nullable=True)
    detail_color = Column(String(7), nullable=True)

    status_set = relationship(
        "StatusSets",
        back_populates="statuses",
        foreign_keys=[status_set_id],
    )
    execution_revisions = relationship(
        "ExecutionRevisions",
        back_populates="status",
        foreign_keys="ExecutionRevisions.status_id",
    )

    __table_args__ = (
        UniqueConstraint(
            "status_set_id",
            "name",
            name="uq_statuses_status_set_name",
        ),
    )