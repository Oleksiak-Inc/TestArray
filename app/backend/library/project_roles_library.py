
from dataclasses import dataclass

from app.backend.library.permissions_library import ProjectPermission


@dataclass(frozen=True)
class ProjectRoleDefinition:
    name: str
    description: str
    permissions: tuple[ProjectPermission, ...]


OWNER_PERMISSIONS = (
    ProjectPermission.PROJECT_WRITE_SCOPED,
    ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
    ProjectPermission.PROJECT_MEMBER_READ_SCOPED,
    ProjectPermission.PROJECT_READ_SCOPED,
    ProjectPermission.TEST_CATALOG_READ_SCOPED,
    ProjectPermission.TEST_CATALOG_WRITE_SCOPED,
    ProjectPermission.TEST_EXECUTION_READ_SCOPED,
    ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
    ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
)

PROJECT_ROLES = (
    ProjectRoleDefinition(
        name="creator",
        description="Full project access; assigned to the project creator.",
        permissions=OWNER_PERMISSIONS,
    ),
    ProjectRoleDefinition(
        name="admin",
        description="Full project access, including project and member administration.",
        permissions=OWNER_PERMISSIONS,
    ),
    ProjectRoleDefinition(
        name="member_manager",
        description="Read the project and manage its members and their roles.",
        permissions=(
            ProjectPermission.PROJECT_READ_SCOPED,
            ProjectPermission.PROJECT_MEMBER_READ_SCOPED,
            ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        ),
    ),
    ProjectRoleDefinition(
        name="test_designer",
        description="Read the project and read or edit its test catalog.",
        permissions=(
            ProjectPermission.PROJECT_READ_SCOPED,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
            ProjectPermission.TEST_CATALOG_WRITE_SCOPED,
        ),
    ),
    ProjectRoleDefinition(
        name="test_lead",
        description="Read the catalog and executions, set up runs, and operate executions.",
        permissions=(
            ProjectPermission.PROJECT_READ_SCOPED,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
            ProjectPermission.TEST_EXECUTION_SETUP_WRITE_SCOPED,
            ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        ),
    ),
    ProjectRoleDefinition(
        name="tester",
        description="Read the catalog and executions, and update executions.",
        permissions=(
            ProjectPermission.PROJECT_READ_SCOPED,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
            ProjectPermission.TEST_EXECUTION_WRITE_SCOPED,
        ),
    ),
    ProjectRoleDefinition(
        name="auditor",
        description="Read project details, the test catalog, and executions.",
        permissions=(
            ProjectPermission.PROJECT_READ_SCOPED,
            ProjectPermission.TEST_CATALOG_READ_SCOPED,
            ProjectPermission.TEST_EXECUTION_READ_SCOPED,
        ),
    ),
)