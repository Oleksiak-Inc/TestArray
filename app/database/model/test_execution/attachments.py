from sqlalchemy import (
    Column,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database.base import Base

class Attachments(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(String(512), nullable=True)

    execution_id = Column(Integer, ForeignKey("executions.id"), nullable=False)
    attached_sequence = Column(Integer, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    edited_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    original_filename = Column(String(255), nullable=False)
    relative_path = Column(String(512), nullable=False)

    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    edited_at = Column(DateTime(timezone=True), onupdate=func.now())

    uploader = relationship(
        "Users", 
        back_populates="uploads", 
        foreign_keys=[uploaded_by]
    )
    editor = relationship(
        "Users", 
        back_populates="edits", 
        foreign_keys=[edited_by]
        )
    execution = relationship(
        "Executions", 
        back_populates="attachments", 
        foreign_keys= [execution_id] #"Executions.attachment_id"
    )


    __table_args__ = (
        CheckConstraint(
            "attached_sequence > 0",
            name="ck_attachment_attached_sequence",
        ),
        UniqueConstraint("relative_path", name="attachment_relative_path_unique"),
        UniqueConstraint(
            "execution_id",
            "attached_sequence",
            name="uq_attachment_execution_timeline_sequence",
        ),
        Index("attachment_uploaded_by_idx", "uploaded_by"),
        Index("attachment_edited_by_idx", "edited_by"),
        Index("attachment_original_filename_idx", "original_filename"),
        Index("attachment_uploaded_at_idx", "uploaded_at"),
        Index(
            "attachment_execution_timeline_idx",
            "execution_id",
            "attached_sequence",
        ),
        Index("attachment_edited_at_idx", "edited_at"),
    )