from sqlalchemy import Boolean, Column, DateTime, Integer, String, func
from sqlalchemy.orm import relationship
from app.database.base import Base

class Users(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    # use_alter ensures the FK is added after both tables exist, avoiding circular migration issues
    first_name = Column(String(255), nullable=False)
    last_name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    password = Column(String(255), nullable=True)

    active = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login_at = Column(DateTime(timezone=True))

    groups_created = relationship(
        "UserGroups",
        foreign_keys="UserGroups.created_by_id",
        back_populates="created_by"
    )

    groups_member = relationship(
        "GroupsMembers",
        foreign_keys="GroupsMembers.user_id",
        back_populates="user"
    )

    projects_member = relationship(
        "ProjectMembers",
        foreign_keys="ProjectMembers.user_id",
        back_populates="user"
    )

    uploads = relationship(
        "Attachments", 
        foreign_keys="Attachments.uploaded_by", 
        back_populates="uploader")
    
    edits = relationship(
        "Attachments",
        foreign_keys="Attachments.edited_by",
        back_populates="editor"
    )
    
    created_executions = relationship(
        "Executions",
        foreign_keys="Executions.created_by",
        back_populates="creator"
    )

    created_execution_revisions = relationship(
        "ExecutionRevisions",
        foreign_keys="ExecutionRevisions.created_by",
        back_populates="creator",
    )

    created_test_case_versions = relationship(
        "TestCaseVersions", 
        foreign_keys="TestCaseVersions.created_by", 
        back_populates="creator")

    created_test_suites = relationship(
        "TestSuites",
        foreign_keys="TestSuites.creator_id",
        back_populates="creator",
    )
    
    sessions = relationship(
        "Sessions",
        foreign_keys="Sessions.user_id", 
        back_populates="user")

    created_runs = relationship(
        "Runs",
        foreign_keys="Runs.created_by",
        back_populates="creator"
    )

    started_runs = relationship(
        "Runs",
        foreign_keys="Runs.started_by",
        back_populates="starter"
    )

    completed_runs = relationship(
        "Runs",
        foreign_keys="Runs.done_by",
        back_populates="closer"
    )

    # incident/revocation models removed from this schema
    
    projects = relationship(
        "Projects",
        foreign_keys="Projects.creator_id",
        back_populates="creator"
    )

    __table_args__ = (
        #Index("user_user_group_idx", "user_group_id"),
    )