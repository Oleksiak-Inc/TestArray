from dataclasses import dataclass

from app.backend.library.platform_groups_library import PLATFORM_GROUPS
from app.database.model.identity.platform_permissions import PlatformPermissions
from app.database.model.identity.user_group_permissions import GroupPermissions
from app.database.model.identity.user_groups import UserGroups
from app.database.session import SessionLocal


@dataclass(frozen=True)
class PlatformGroupSeedSummary:
    groups_created: int
    assignments_created: int
    assignments_removed: int


def seed_platform_groups() -> PlatformGroupSeedSummary:
    with SessionLocal.begin() as db:
        requested_permission_codes = {
            permission.code
            for group_definition in PLATFORM_GROUPS
            for permission in group_definition.permissions
        }
        permissions = (
            db.query(PlatformPermissions)
            .filter(PlatformPermissions.code.in_(requested_permission_codes))
            .all()
        )
        permissions_by_code = {permission.code: permission for permission in permissions}
        missing_permission_codes = requested_permission_codes - permissions_by_code.keys()
        if missing_permission_codes:
            missing_codes = ", ".join(sorted(missing_permission_codes))
            raise RuntimeError(
                f"Cannot seed platform groups; platform permissions are missing: {missing_codes}"
            )

        groups_by_name = {
            group.name: group
            for group in db.query(UserGroups)
            .filter(UserGroups.name.in_(group.name for group in PLATFORM_GROUPS))
            .all()
        }
        groups_created = 0
        assignments_created = 0
        assignments_removed = 0

        for group_definition in PLATFORM_GROUPS:
            group = groups_by_name.get(group_definition.name)
            if group is None:
                group = UserGroups(name=group_definition.name, created_by_id=None)
                db.add(group)
                db.flush()
                groups_by_name[group_definition.name] = group
                groups_created += 1

            existing_permission_ids = {
                permission_id
                for (permission_id,) in db.query(GroupPermissions.permission_id)
                .filter(GroupPermissions.group_id == group.id)
                .all()
            }
            requested_permission_ids = {
                permissions_by_code[permission.code].id
                for permission in group_definition.permissions
            }
            obsolete_permission_ids = existing_permission_ids - requested_permission_ids
            if obsolete_permission_ids:
                (
                    db.query(GroupPermissions)
                    .filter(
                        GroupPermissions.group_id == group.id,
                        GroupPermissions.permission_id.in_(obsolete_permission_ids),
                    )
                    .delete(synchronize_session=False)
                )
                assignments_removed += len(obsolete_permission_ids)

            for permission in group_definition.permissions:
                permission_id = permissions_by_code[permission.code].id
                if permission_id in existing_permission_ids:
                    continue
                db.add(
                    GroupPermissions(
                        group_id=group.id,
                        permission_id=permission_id,
                    )
                )
                existing_permission_ids.add(permission_id)
                assignments_created += 1

    return PlatformGroupSeedSummary(
        groups_created=groups_created,
        assignments_created=assignments_created,
        assignments_removed=assignments_removed,
    )