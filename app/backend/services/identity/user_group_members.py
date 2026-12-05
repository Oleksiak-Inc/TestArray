from sqlalchemy import and_, or_, true, tuple_
from sqlalchemy.orm import Session

from app.backend.schemas.identity.user_group_members import (
    GroupMemberActionsServiceRequest,
    GroupMemberJoinResponse,
    GroupMemberQueryServiceRequest,
    GroupMemberResponse,
    GroupMembershipReplacementServiceRequest,
)
from app.backend.services.identity.platform_admin_audit import (
    record_platform_admin_audit,
)
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_groups import UserGroups
from app.database.model.identity.users import Users


class UserGroupMembersService:
    def __init__(self, db: Session):
        self.db = db

    def query(
        self,
        request: GroupMemberQueryServiceRequest,
    ) -> list[GroupMemberJoinResponse]:
        queries = request.queries
        if not queries:
            return []

        query = (
            self.db.query(
                Users.id.label("user_id"),
                Users.first_name,
                Users.last_name,
                Users.email,
                UserGroups.id.label("group_id"),
                UserGroups.name.label("group_name"),
            )
            .join(GroupsMembers, GroupsMembers.user_id == Users.id)
            .join(UserGroups, GroupsMembers.group_id == UserGroups.id)
        )
        alternatives = []
        for filter_request in queries:
            filters = filter_request.model_dump(exclude_none=True)
            conditions = []
            if filters.get("user_id") is not None:
                conditions.append(
                    GroupsMembers.user_id.in_(filters["user_id"])
                )
            if filters.get("group_id") is not None:
                conditions.append(
                    GroupsMembers.group_id.in_(filters["group_id"])
                )
            alternatives.append(
                and_(*conditions) if conditions else true()
            )

        group_members = (
            query.filter(or_(*alternatives))
            .order_by(GroupsMembers.user_id, GroupsMembers.group_id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        return [
            GroupMemberJoinResponse(
                user_id=member.user_id,
                first_name=member.first_name,
                last_name=member.last_name,
                email=member.email,
                group_id=member.group_id,
                group_name=member.group_name,
            )
            for member in group_members
        ]

    def assign(
        self,
        request: GroupMemberActionsServiceRequest,
    ) -> list[GroupMemberResponse]:
        actions = request.actions
        if not actions:
            return []

        user_ids = {action.user_id for action in actions}
        group_ids = {action.group_id for action in actions}

        existing_user_ids = {
            user_id
            for (user_id,) in self.db.query(Users.id)
            .filter(Users.id.in_(user_ids))
            .order_by(Users.id)
            .with_for_update()
            .all()
        }
        if user_ids - existing_user_ids:
            raise ValueError("No users found.")

        existing_group_ids = {
            group_id
            for (group_id,) in self.db.query(UserGroups.id)
            .filter(UserGroups.id.in_(group_ids))
            .all()
        }
        if group_ids - existing_group_ids:
            raise ValueError("No user groups found.")

        requested_pairs = {
            (action.user_id, action.group_id)
            for action in actions
        }
        before = {user_id: [] for user_id in user_ids}
        before_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id.in_(user_ids))
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for user_id, group_id, group_name in before_rows:
            before[user_id].append({"id": group_id, "name": group_name})
        existing_pairs = set(
            self.db.query(
                GroupsMembers.user_id,
                GroupsMembers.group_id,
            )
            .filter(
                tuple_(
                    GroupsMembers.user_id,
                    GroupsMembers.group_id,
                ).in_(requested_pairs)
            )
            .all()
        )
        assigned_groups = []
        seen_pairs = set()
        for action in actions:
            pair = (action.user_id, action.group_id)
            if pair in seen_pairs or pair in existing_pairs:
                continue
            seen_pairs.add(pair)
            self.db.add(
                GroupsMembers(
                    user_id=action.user_id,
                    group_id=action.group_id,
                )
            )
            assigned_groups.append(
                GroupMemberResponse(
                    user_id=action.user_id,
                    group_id=action.group_id,
                )
            )
        self.db.flush()
        after = {user_id: [] for user_id in user_ids}
        after_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id.in_(user_ids))
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for user_id, group_id, group_name in after_rows:
            after[user_id].append({"id": group_id, "name": group_name})
        for user_id, previous_groups in before.items():
            current_groups = after[user_id]
            if previous_groups == current_groups:
                continue
            record_platform_admin_audit(
                self.db,
                action="group_memberships_changed",
                actor_user_id=request.actor_user_id,
                target_user_id=user_id,
                before_state={"groups": previous_groups},
                after_state={"groups": current_groups},
            )
        self.db.commit()
        return assigned_groups

    def remove(
        self,
        request: GroupMemberActionsServiceRequest,
    ) -> list[GroupMemberResponse]:
        actions = request.actions
        if not actions:
            return []

        requested_pairs = list(
            dict.fromkeys(
                (action.user_id, action.group_id)
                for action in actions
            )
        )
        user_ids = {user_id for user_id, _ in requested_pairs}
        (
            self.db.query(Users.id)
            .filter(Users.id.in_(user_ids))
            .order_by(Users.id)
            .with_for_update()
            .all()
        )
        existing_assignments = (
            self.db.query(GroupsMembers)
            .filter(
                tuple_(
                    GroupsMembers.user_id,
                    GroupsMembers.group_id,
                ).in_(requested_pairs)
            )
            .all()
        )
        requested_pair_set = set(requested_pairs)
        assignments_by_pair = {
            (assignment.user_id, assignment.group_id): assignment
            for assignment in existing_assignments
            if (assignment.user_id, assignment.group_id) in requested_pair_set
        }

        before = {user_id: [] for user_id in user_ids}
        before_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id.in_(user_ids))
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for user_id, group_id, group_name in before_rows:
            before[user_id].append({"id": group_id, "name": group_name})
        removed_groups = []
        for user_id, group_id in requested_pairs:
            assignment = assignments_by_pair.get((user_id, group_id))
            if assignment is None:
                continue
            self.db.delete(assignment)
            removed_groups.append(
                GroupMemberResponse(user_id=user_id, group_id=group_id)
            )
        self.db.flush()
        after = {user_id: [] for user_id in user_ids}
        after_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id.in_(user_ids))
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for user_id, group_id, group_name in after_rows:
            after[user_id].append({"id": group_id, "name": group_name})
        for user_id, previous_groups in before.items():
            current_groups = after[user_id]
            if previous_groups == current_groups:
                continue
            record_platform_admin_audit(
                self.db,
                action="group_memberships_changed",
                actor_user_id=request.actor_user_id,
                target_user_id=user_id,
                before_state={"groups": previous_groups},
                after_state={"groups": current_groups},
            )
        self.db.commit()
        return removed_groups

    def replace_user_groups(
        self,
        request: GroupMembershipReplacementServiceRequest,
    ) -> list[GroupMemberResponse]:
        user_id = request.user_id
        group_ids = request.group_ids
        user = (
            self.db.query(Users)
            .filter(Users.id == user_id)
            .with_for_update()
            .one_or_none()
        )
        if user is None:
            raise ValueError("User not found.")

        requested_group_ids = set(group_ids)
        groups = (
            self.db.query(UserGroups.id)
            .filter(UserGroups.id.in_(requested_group_ids))
            .all()
            if requested_group_ids
            else []
        )
        found_group_ids = {group_id for (group_id,) in groups}
        if requested_group_ids - found_group_ids:
            raise ValueError("One or more user groups were not found.")

        before = {user_id: []}
        before_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id == user_id)
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for snapshot_user_id, group_id, group_name in before_rows:
            before[snapshot_user_id].append({"id": group_id, "name": group_name})
        current_group_ids = {
            group_id
            for (group_id,) in self.db.query(GroupsMembers.group_id)
            .filter(GroupsMembers.user_id == user_id)
            .all()
        }
        for assignment in (
            self.db.query(GroupsMembers)
            .filter(
                GroupsMembers.user_id == user_id,
                GroupsMembers.group_id.in_(current_group_ids - requested_group_ids),
            )
            .all()
            if current_group_ids - requested_group_ids
            else []
        ):
            self.db.delete(assignment)
        for group_id in requested_group_ids - current_group_ids:
            self.db.add(GroupsMembers(user_id=user_id, group_id=group_id))

        self.db.flush()
        after = {user_id: []}
        after_rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id == user_id)
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for snapshot_user_id, group_id, group_name in after_rows:
            after[snapshot_user_id].append({"id": group_id, "name": group_name})
        for snapshot_user_id, previous_groups in before.items():
            current_groups = after[snapshot_user_id]
            if previous_groups == current_groups:
                continue
            record_platform_admin_audit(
                self.db,
                action="group_memberships_changed",
                actor_user_id=request.actor_user_id,
                target_user_id=snapshot_user_id,
                before_state={"groups": previous_groups},
                after_state={"groups": current_groups},
            )
        self.db.commit()
        return [
            GroupMemberResponse(user_id=user_id, group_id=group_id)
            for group_id in sorted(requested_group_ids)
        ]
