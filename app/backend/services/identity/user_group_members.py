from sqlalchemy import and_, or_, true, tuple_

from app.backend.schemas.identity.user_group_members import (
    GroupMemberActionRequest,
    GroupMemberFilterParams,
    GroupMemberJoinResponse,
    GroupMemberResponse,
)
from app.backend.services.identity.platform_admin_audit import (
    record_platform_admin_audit,
)
from app.backend.services.utils.service import BaseOperations
from app.database.model.identity.user_group_members import GroupsMembers
from app.database.model.identity.user_groups import UserGroups
from app.database.model.identity.users import Users


class UserGroupMembersService(BaseOperations):
    def _super_group_id(self, *, lock: bool = False) -> int | None:
        query = self.db.query(UserGroups.id).filter(UserGroups.name == "super")
        if lock:
            query = query.with_for_update()
        row = query.one_or_none()
        return row[0] if row else None

    def _require_super_admin(
        self,
        actor_user_id: int,
        super_group_id: int,
    ) -> None:
        actor_is_super_admin = (
            self.db.query(GroupsMembers.user_id)
            .filter(
                GroupsMembers.user_id == actor_user_id,
                GroupsMembers.group_id == super_group_id,
            )
            .first()
            is not None
        )
        if not actor_is_super_admin:
            raise PermissionError(
                "Only a super administrator can change super group membership."
            )

    def _active_super_admin_ids(self, super_group_id: int) -> set[int]:
        return {
            user_id
            for (user_id,) in (
                self.db.query(Users.id)
                .join(GroupsMembers, GroupsMembers.user_id == Users.id)
                .filter(
                    GroupsMembers.group_id == super_group_id,
                    Users.active.is_(True),
                )
                .all()
            )
        }

    def _prevent_removing_last_active_super_admin(
        self,
        super_group_id: int,
        user_ids_to_remove: set[int],
    ) -> None:
        active_super_admin_ids = self._active_super_admin_ids(super_group_id)
        if (
            active_super_admin_ids
            and active_super_admin_ids.issubset(user_ids_to_remove)
        ):
            raise ValueError("Cannot remove the last active super administrator.")

    def _group_snapshots(
        self,
        user_ids: set[int],
    ) -> dict[int, list[dict[str, int | str]]]:
        snapshots: dict[int, list[dict[str, int | str]]] = {
            user_id: [] for user_id in user_ids
        }
        if not user_ids:
            return snapshots

        rows = (
            self.db.query(GroupsMembers.user_id, UserGroups.id, UserGroups.name)
            .join(UserGroups, UserGroups.id == GroupsMembers.group_id)
            .filter(GroupsMembers.user_id.in_(user_ids))
            .order_by(GroupsMembers.user_id, UserGroups.name, UserGroups.id)
            .all()
        )
        for user_id, group_id, group_name in rows:
            snapshots[user_id].append({"id": group_id, "name": group_name})
        return snapshots

    def _record_group_changes(
        self,
        *,
        actor_user_id: int,
        before: dict[int, list[dict[str, int | str]]],
        after: dict[int, list[dict[str, int | str]]],
    ) -> None:
        for user_id, previous_groups in before.items():
            current_groups = after[user_id]
            if previous_groups == current_groups:
                continue
            record_platform_admin_audit(
                self.db,
                action="group_memberships_changed",
                actor_user_id=actor_user_id,
                target_user_id=user_id,
                before_state={"groups": previous_groups},
                after_state={"groups": current_groups},
            )

    def query(
        self,
        queries: list[GroupMemberFilterParams],
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[GroupMemberJoinResponse]:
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
        for request in queries:
            filters = request.model_dump(exclude_none=True)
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
            .offset(offset)
            .limit(limit)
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
        actions: list[GroupMemberActionRequest],
        *,
        actor_user_id: int,
    ) -> list[GroupMemberResponse]:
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

        super_group_id = self._super_group_id()
        if super_group_id in group_ids:
            super_group_id = self._super_group_id(lock=True)
            if super_group_id is not None:
                self._require_super_admin(actor_user_id, super_group_id)

        requested_pairs = {
            (action.user_id, action.group_id)
            for action in actions
        }
        before = self._group_snapshots(user_ids)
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
            self.add(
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
        self._record_group_changes(
            actor_user_id=actor_user_id,
            before=before,
            after=self._group_snapshots(user_ids),
        )
        self.commit()
        return assigned_groups

    def remove(
        self,
        actions: list[GroupMemberActionRequest],
        *,
        actor_user_id: int,
    ) -> list[GroupMemberResponse]:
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
        requested_super_user_ids: set[int] = set()
        super_group_id = self._super_group_id()
        if (
            super_group_id is not None
            and any(group_id == super_group_id for _, group_id in requested_pairs)
        ):
            super_group_id = self._super_group_id(lock=True)
            if super_group_id is not None:
                self._require_super_admin(actor_user_id, super_group_id)
                requested_super_user_ids = {
                    user_id
                    for user_id, group_id in requested_pairs
                    if group_id == super_group_id
                }
                self._prevent_removing_last_active_super_admin(
                    super_group_id,
                    requested_super_user_ids,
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

        before = self._group_snapshots(user_ids)
        removed_groups = []
        for user_id, group_id in requested_pairs:
            assignment = assignments_by_pair.get((user_id, group_id))
            if assignment is None:
                continue
            self.delete(assignment)
            removed_groups.append(
                GroupMemberResponse(user_id=user_id, group_id=group_id)
            )
        self.db.flush()
        self._record_group_changes(
            actor_user_id=actor_user_id,
            before=before,
            after=self._group_snapshots(user_ids),
        )
        self.commit()
        return removed_groups

    def replace_user_groups(
        self,
        user_id: int,
        group_ids: list[int],
        *,
        actor_user_id: int,
    ) -> list[GroupMemberResponse]:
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

        before = self._group_snapshots({user_id})
        current_group_ids = {
            group_id
            for (group_id,) in self.db.query(GroupsMembers.group_id)
            .filter(GroupsMembers.user_id == user_id)
            .all()
        }
        super_group_id = self._super_group_id()
        if (
            super_group_id is not None
            and (super_group_id in current_group_ids)
            != (super_group_id in requested_group_ids)
        ):
            super_group_id = self._super_group_id(lock=True)
            if super_group_id is not None:
                self._require_super_admin(actor_user_id, super_group_id)
                if super_group_id in current_group_ids:
                    self._prevent_removing_last_active_super_admin(
                        super_group_id,
                        {user_id},
                    )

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
        self._record_group_changes(
            actor_user_id=actor_user_id,
            before=before,
            after=self._group_snapshots({user_id}),
        )
        self.commit()
        return [
            GroupMemberResponse(user_id=user_id, group_id=group_id)
            for group_id in sorted(requested_group_ids)
        ]
