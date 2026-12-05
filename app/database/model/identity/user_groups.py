from sqlalchemy import Column, Index, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from app.database.base import Base

class UserGroups(Base):
    __tablename__ = "user_groups"
    id = Column(Integer, primary_key=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String(255), unique=True, nullable=False)

    # ---- relationships ----
    created_by = relationship(
        "Users",
        foreign_keys=[created_by_id],
        back_populates="groups_created"
    )

    members = relationship(
        "GroupsMembers",
        back_populates="group"
    )

    group_permissions = relationship(
        "GroupPermissions",
        back_populates="group",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("user_group_created_by_idx", "created_by_id"),
    )