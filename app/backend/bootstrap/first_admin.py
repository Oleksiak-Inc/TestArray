import getpass
import hmac
import sys

from sqlalchemy.exc import IntegrityError

from app.backend.schemas.identity.user import UserCreateRequest
from app.backend.services.identity.platform_admin_audit import (
    record_platform_admin_audit,
)
from app.database.model.identity.platform_admin_bootstrap_state import (
    PlatformAdminBootstrapState,
)
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_groups import UserGroups
from app.database.model.identity.users import Users
from app.database.session import SessionLocal
from app.utils.config import settings
from app.utils.security.password import PasswordHasher


def main() -> int:
    expected_token = settings.FIRST_ADMIN_BOOTSTRAP_TOKEN
    if not expected_token or len(expected_token) < 32:
        print(
            "FIRST_ADMIN_BOOTSTRAP_TOKEN must be configured with at least 32 characters.",
            file=sys.stderr,
        )
        return 1

    supplied_token = getpass.getpass("Bootstrap token: ")
    if not hmac.compare_digest(
        supplied_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        print("Invalid bootstrap token.", file=sys.stderr)
        return 1

    first_name = input("First name: ").strip()
    last_name = input("Last name: ").strip()
    email = input("Email: ").strip()
    password = getpass.getpass("Password: ")
    password_confirmation = getpass.getpass("Confirm password: ")
    if password != password_confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1
    if input(f"Type {email} to confirm first-admin creation: ").strip() != email:
        print("Email confirmation did not match.", file=sys.stderr)
        return 1

    try:
        user_request = UserCreateRequest(
            first_name=first_name,
            last_name=last_name,
            email=email,
            password=password,
        )
        with SessionLocal.begin() as db:
            if db.get(PlatformAdminBootstrapState, 1) is not None:
                raise ValueError("First-admin bootstrap has already completed.")

            existing_human_superuser = (
                db.query(Users.id)
                .join(GroupsMembers, GroupsMembers.user_id == Users.id)
                .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
                .filter(
                    UserGroups.name == "super",
                    Users.active.is_(True),
                    Users.password.is_not(None),
                )
                .first()
            )
            if existing_human_superuser is not None:
                raise ValueError(
                    "An active human superuser already exists; refusing bootstrap."
                )

            super_group = (
                db.query(UserGroups)
                .filter(UserGroups.name == "super")
                .one_or_none()
            )
            if super_group is None:
                raise RuntimeError(
                    "The seeded super group does not exist; start the application "
                    "once to apply its bootstrap first."
                )

            email = str(user_request.email).lower()
            if db.query(Users.id).filter(Users.email == email).first():
                raise ValueError(f"User with email '{email}' already exists.")
            user = Users(
                first_name=user_request.first_name,
                last_name=user_request.last_name,
                email=email,
                password=PasswordHasher.hash(user_request.password),
            )
            db.add(user)
            db.flush()
            user.active = True
            db.add(GroupsMembers(user_id=user.id, group_id=super_group.id))
            db.flush()
            db.add(
                PlatformAdminBootstrapState(
                    id=1,
                    target_user_id=user.id,
                )
            )
            record_platform_admin_audit(
                db,
                action="first_admin_bootstrap",
                actor_user_id=None,
                target_user_id=user.id,
                before_state=None,
                after_state={
                    "active": True,
                    "groups": [{"id": super_group.id, "name": super_group.name}],
                },
            )
            created_user_id = user.id
    except IntegrityError:
        print(
            "First-admin bootstrap failed because of a database conflict; "
            "the transaction was rolled back.",
            file=sys.stderr,
        )
        return 1
    except (ValueError, RuntimeError) as exc:
        print(f"First-admin bootstrap failed: {exc}", file=sys.stderr)
        return 1

    print(f"First human administrator created (user id {created_user_id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
