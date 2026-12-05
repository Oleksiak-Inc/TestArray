from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class TestCaseVersions(Base):
    __tablename__ = "test_case_versions"

    id = Column(Integer, primary_key=True)
    test_case_id = Column(Integer, ForeignKey("test_cases.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status_set_id = Column(
        Integer,
        ForeignKey("status_sets.id"),
        nullable=False,
    )
    environment_shape_id = Column(
        Integer,
        ForeignKey("environment_shapes.id"),
        nullable=True,
    )

    release_ready = Column(Boolean, default=False)
    parent_version_id = Column(
        Integer,
        nullable=True,
    )
    copied_from_version_id = Column(
        Integer,
        ForeignKey("test_case_versions.id"),
        nullable=True,
    )
    name = Column(String)
    description = Column(Text)
    steps = Column(Text)
    expected_result = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    test_case = relationship(
        "TestCases",
        back_populates="versions",
        foreign_keys=[test_case_id],
    )
    status_set = relationship(
        "StatusSets",
        back_populates="test_case_versions",
        foreign_keys=[status_set_id],
    )
    environment_shape = relationship(
        "EnvironmentShapes",
        back_populates="test_case_versions",
        foreign_keys=[environment_shape_id],
    )
    parent_version = relationship(
        "TestCaseVersions",
        remote_side=[id],
        back_populates="child_versions",
        foreign_keys=[parent_version_id],
    )
    child_versions = relationship(
        "TestCaseVersions",
        back_populates="parent_version",
        foreign_keys=[parent_version_id],
    )
    copied_from_version = relationship(
        "TestCaseVersions",
        remote_side=[id],
        foreign_keys=[copied_from_version_id],
    )
    creator = relationship(
        "Users",
        foreign_keys=[created_by],
        back_populates="created_test_case_versions",
    )
    executions = relationship(
        "Executions",
        back_populates="test_case_version",
        foreign_keys="Executions.test_case_version_id",
    )
    __table_args__ = (
        UniqueConstraint(
            "test_case_id",
            "id",
            name="test_case_version_case_id_unique",
        ),
        ForeignKeyConstraint(
            ["test_case_id", "parent_version_id"],
            ["test_case_versions.test_case_id", "test_case_versions.id"],
            name="test_case_versions_parent_case_fkey",
        ),
        Index("test_case_version_test_case_idx", "test_case_id"),
        Index("test_case_version_created_at_idx", "created_at"),
        Index("test_case_version_created_by_idx", "created_by"),
        Index("test_case_version_status_set_idx", "status_set_id"),
        Index("test_case_version_environment_shape_idx", "environment_shape_id"),
        Index("test_case_version_copied_from_idx", "copied_from_version_id"),
        Index(
            "test_case_version_parent_idx",
            "parent_version_id",
            unique=True,
            sqlite_where=text("parent_version_id IS NOT NULL"),
            postgresql_where=text("parent_version_id IS NOT NULL"),
        ),
        Index(
            "test_case_version_single_root_idx",
            "test_case_id",
            unique=True,
            sqlite_where=text("parent_version_id IS NULL"),
            postgresql_where=text("parent_version_id IS NULL"),
        ),
    )