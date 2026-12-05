from sqlalchemy.orm import Session

from app.backend.library.platform_groups_library import PlatformGroupDefinition
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_groups import UserGroups


def assign_platform_group_membership(
    db: Session,
    user_id: int,
    groups_to_assign: tuple[PlatformGroupDefinition, ...],
) -> int:
    group_names = {group.name for group in groups_to_assign}
    groups = (
        db.query(UserGroups)
        .filter(UserGroups.name.in_(group_names))
        .all()
    )
    groups_by_name = {group.name: group for group in groups}
    missing_groups = group_names - groups_by_name.keys()
    if missing_groups:
        missing_names = ", ".join(sorted(missing_groups))
        raise RuntimeError(
            f"Cannot assign platform memberships; groups are missing: {missing_names}"
        )

    group_ids = [group.id for group in groups_by_name.values()]
    existing_group_ids = {
        group_id
        for (group_id,) in db.query(GroupsMembers.group_id)
        .filter(
            GroupsMembers.user_id == user_id,
            GroupsMembers.group_id.in_(group_ids),
        )
        .all()
    }

    memberships_created = 0
    for group in groups_by_name.values():
        if group.id in existing_group_ids:
            continue
        db.add(GroupsMembers(user_id=user_id, group_id=group.id))
        memberships_created += 1

    return memberships_created
