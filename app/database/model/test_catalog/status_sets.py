from sqlalchemy import Column, Integer, String
from app.database.base import Base
from sqlalchemy.orm import relationship

class StatusSets(Base):
    __tablename__ = "status_sets"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, nullable=False)

    statuses = relationship(
        "Statuses",
        back_populates="status_set",
        foreign_keys="Statuses.status_set_id"
    )
    
    test_case_versions = relationship(
        "TestCaseVersions",
        back_populates="status_set",
        foreign_keys="TestCaseVersions.status_set_id"
    )
