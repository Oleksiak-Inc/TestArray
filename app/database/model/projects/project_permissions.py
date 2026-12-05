from sqlalchemy import Column, Integer, String
from app.database.base import Base
from sqlalchemy.orm import relationship

class ProjectPermissions(Base):
    __tablename__ = "project_permissions"

    id = Column(Integer, primary_key=True)
    code = Column(String(100), unique=True, nullable=False)
    description = Column(String(255), nullable=False)

    # relationships
    project_role_permissions = relationship(
        "ProjectRolePermissions",
        back_populates="permission",
    )
