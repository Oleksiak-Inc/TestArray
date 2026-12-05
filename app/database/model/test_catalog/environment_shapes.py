from sqlalchemy import Column, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database.base import Base


class EnvironmentShapes(Base):
    __tablename__ = "environment_shapes"

    id = Column(Integer, primary_key=True)
    environment_shape = Column(JSONB, nullable=False)

    test_case_versions = relationship(
        "TestCaseVersions",
        back_populates="environment_shape",
        foreign_keys="TestCaseVersions.environment_shape_id",
    )
