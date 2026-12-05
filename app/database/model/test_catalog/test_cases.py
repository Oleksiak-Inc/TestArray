from sqlalchemy import Column, ForeignKey, Index, Integer
from app.database.base import Base
from sqlalchemy.orm import relationship


class TestCases(Base):
    __tablename__ = "test_cases"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)

    versions = relationship("TestCaseVersions", back_populates="test_case", foreign_keys="TestCaseVersions.test_case_id")
    category = relationship(
        "Categories",
        back_populates="test_cases",
        foreign_keys=[category_id],
    )

    __table_args__ = (
        Index("test_case_category_idx", "category_id"),
    )