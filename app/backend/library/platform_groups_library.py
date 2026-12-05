
from dataclasses import dataclass

from app.backend.library.permissions_library import PlatformPermission


@dataclass(frozen=True)
class PlatformGroupDefinition:
    name: str
    permissions: tuple[PlatformPermission, ...]

PLATFORM_GROUPS = (
    PlatformGroupDefinition(
        name="super",
        permissions=tuple(PlatformPermission),
    ),
    PlatformGroupDefinition(
        name="platform_user_admin",
        permissions=(
            PlatformPermission.USER_ACTIVATE,
            PlatformPermission.USER_READ,
        ),
    ),
    PlatformGroupDefinition(
        name="platform_access_admin",
        permissions=(
            PlatformPermission.USER_READ,
            PlatformPermission.USER_GROUP_READ,
            PlatformPermission.USER_GROUP_MEMBERS_READ,
            PlatformPermission.USER_GROUP_MEMBERS_WRITE,
        ),
    ),
    PlatformGroupDefinition(
        name="client_project_admin",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.CLIENT_WRITE,
            PlatformPermission.PROJECT_WRITE,
        ),
    ),
    PlatformGroupDefinition(
        name="project_member_admin",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.USER_READ,
            PlatformPermission.PROJECT_MEMBERS_READ,
            PlatformPermission.PROJECT_MEMBERS_WRITE,
        ),
    ),
    PlatformGroupDefinition(
        name="test_catalog_reader",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.TEST_CATALOG_READ,
        ),
    ),
    PlatformGroupDefinition(
        name="test_catalog_editor",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.TEST_CATALOG_READ,
            PlatformPermission.TEST_CATALOG_WRITE,
        ),
    ),
    PlatformGroupDefinition(
        name="test_execution_reader",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.TEST_EXECUTION_READ,
        ),
    ),
    PlatformGroupDefinition(
        name="test_executor",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.TEST_EXECUTION_READ,
            PlatformPermission.TEST_EXECUTION_WRITE,
        ),
    ),
    PlatformGroupDefinition(
        name="test_run_coordinator",
        permissions=(
            PlatformPermission.CLIENT_PROJECT_READ,
            PlatformPermission.TEST_CATALOG_READ,
            PlatformPermission.TEST_EXECUTION_READ,
            PlatformPermission.TEST_EXECUTION_SETUP_WRITE,
        ),
    ),
)
