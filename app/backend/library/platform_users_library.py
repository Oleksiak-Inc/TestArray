from dataclasses import dataclass

from app.backend.library.platform_groups_library import (
    PLATFORM_GROUPS,
    PlatformGroupDefinition,
)


@dataclass(frozen=True)
class PlatformUserDefinition:
    first_name: str
    last_name: str
    email: str
    password: str | None
    groups: tuple[PlatformGroupDefinition, ...]


PLATFORM_USERS = (
    PlatformUserDefinition(
        first_name="testarray",
        last_name="system",
        email="testarray@system.local",
        password=None,
        groups=(PLATFORM_GROUPS[0],),
    ),
)

unknown_platform_groups = {
    group.name
    for user in PLATFORM_USERS
    for group in user.groups
    if group not in PLATFORM_GROUPS
}
if unknown_platform_groups:
    unknown_groups = ", ".join(sorted(unknown_platform_groups))
    raise ValueError(f"Platform users reference undefined groups: {unknown_groups}")
