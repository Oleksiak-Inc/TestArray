from dataclasses import dataclass

from app.backend.bootstrap.platform_group_membership import (
    assign_platform_group_membership,
)
from app.backend.library.platform_users_library import PLATFORM_USERS
from app.database.model.identity.users import Users
from app.database.session import SessionLocal


@dataclass(frozen=True)
class PlatformUserSeedSummary:
    users_created: int
    memberships_created: int


def seed_platform_users() -> PlatformUserSeedSummary:
    users_created = 0
    memberships_created = 0

    with SessionLocal.begin() as db:
        for definition in PLATFORM_USERS:
            user = (
                db.query(Users)
                .filter(Users.email == definition.email)
                .one_or_none()
            )
            if user is None:
                user = Users(
                    first_name=definition.first_name,
                    last_name=definition.last_name,
                    email=definition.email,
                    password=definition.password,
                )
                db.add(user)
                db.flush()
                users_created += 1

            memberships_created += assign_platform_group_membership(
                db=db,
                user_id=user.id,
                groups_to_assign=definition.groups,
            )

    return PlatformUserSeedSummary(
        users_created=users_created,
        memberships_created=memberships_created,
    )
