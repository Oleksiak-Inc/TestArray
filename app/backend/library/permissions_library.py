
"""Permission definitions for platform-wide actions and project scope."""

from enum import Enum


class ProjectPermission(Enum):
    PROJECT_WRITE_SCOPED = ("project.write.scoped", "update the project")
    TEST_CATALOG_READ_SCOPED = (
        "test_catalog.read.scoped",
        "read test catalog content in the project",
    )
    TEST_CATALOG_WRITE_SCOPED = (
        "test_catalog.write.scoped",
        "create and edit test catalog content in the project",
    )
    TEST_EXECUTION_READ_SCOPED = (
        "test_execution.read.scoped",
        "read executions in the project",
    )
    TEST_EXECUTION_SETUP_WRITE_SCOPED = (
        "test_execution.setup.write.scoped",
        "create, populate, start, and close runs in the project",
    )
    TEST_EXECUTION_WRITE_SCOPED = (
        "test_execution.write.scoped",
        "update executions in the project",
    )
    PROJECT_MEMBER_WRITE_SCOPED = (
        "project_member.write.scoped",
        "assign users to project roles",
    )
    PROJECT_MEMBER_READ_SCOPED = (
        "project_member.read.scoped",
        "read project members and their roles",
    )
    PROJECT_READ_SCOPED = (
        "project.read.scoped",
        "read basic project information",
    )

    @property
    def code(self) -> str:
        return self.value[0]

    @property
    def description(self) -> str:
        return self.value[1]


class PlatformPermission(Enum):
    USER_ACTIVATE = ("user.activate", "activate the user")
    USER_WRITE = ("user.write", "create the user")
    USER_READ = ("user.read", "read the user")
    USER_GROUP_WRITE = ("user_group.write", "create the user group")
    USER_GROUP_READ = ("user_group.read", "read the user group")
    USER_GROUP_MEMBERS_WRITE = ("user_group_members.write", "assign and remove users from groups")
    USER_GROUP_MEMBERS_READ = ("user_group_members.read", "read the users assigned to groups")
    USER_GROUP_PERMISSIONS_WRITE = ("user_group_permissions.write", "assign and remove permissions from groups")
    USER_GROUP_PERMISSIONS_READ = ("user_group_permissions.read", "read the permissions assigned to groups")
    PLATFORM_PERMISSIONS_READ = ("platform_permissions.read", "read the platform permissions")
    TEST_CATALOG_READ = ("test_catalog.read", "read the test catalog")
    TEST_CATALOG_WRITE = ("test_catalog.write", "write the test catalog")
    TEST_EXECUTION_READ = ("test_execution.read", "read test executions")
    TEST_EXECUTION_SETUP_WRITE = (
        "test_execution.setup.write",
        "create, populate, start, and close test runs",
    )
    TEST_EXECUTION_WRITE = (
        "test_execution.write",
        "update test executions",
    )
    PROJECT_MEMBERS_WRITE = (
        "project_members.write",
        "assign users to project roles",
    )
    PROJECT_MEMBERS_READ = (
        "project_members.read",
        "read project members and their roles",
    )
    CLIENT_PROJECT_READ = (
        "client_project.read",
        "read clients and projects",
    )
    CLIENT_WRITE = ("client.write", "write any client")
    PROJECT_WRITE = ("project.write", "write any project")

    @property
    def code(self) -> str:
        return self.value[0]

    @property
    def description(self) -> str:
        return self.value[1]


PROJECT_PERMISSIONS = tuple(ProjectPermission)
PLATFORM_PERMISSIONS = tuple(PlatformPermission)
