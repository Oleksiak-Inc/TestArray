from sqlalchemy import Column, ForeignKey, Index, Integer, String, UniqueConstraint
from app.database.base import Base
from sqlalchemy.orm import relationship

class Categories(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    test_suite_id = Column(
        Integer,
        ForeignKey("test_suites.id"),
        nullable=False,
    )
    name = Column(String(255), nullable=False)

    test_suite = relationship(
        "TestSuites",
        back_populates="categories",
        foreign_keys=[test_suite_id],
    )
    test_cases = relationship(
        "TestCases",
        back_populates="category",
        foreign_keys="TestCases.category_id",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("test_suite_id", "name", name="category_suite_name_unique"),
        Index("category_test_suite_idx", "test_suite_id"),
    )