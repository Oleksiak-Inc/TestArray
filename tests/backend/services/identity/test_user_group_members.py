import unittest
from unittest.mock import patch

from app.backend.schemas.identity.user_group_members import GroupMemberActionRequest
from app.backend.services.identity.user_group_members import UserGroupMembersService

from tests.backend.services._support import QueryResult, ScriptedSession


class UserGroupMembersServiceTests(unittest.TestCase):
    def test_empty_assignment_is_a_no_op(self):
        db = ScriptedSession()

        self.assertEqual(UserGroupMembersService(db).assign([], actor_user_id=1), [])
        self.assertEqual(db.queries, [])
        self.assertEqual(db.commits, 0)

    def test_assignment_rejects_unknown_user_before_writing(self):
        db = ScriptedSession(QueryResult(rows=[]))

        with self.assertRaisesRegex(ValueError, "No users found"):
            UserGroupMembersService(db).assign(
                [GroupMemberActionRequest(user_id=2, group_id=3)],
                actor_user_id=1,
            )

        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)

    def test_assignment_deduplicates_pairs_and_commits_once(self):
        db = ScriptedSession(
            QueryResult(rows=[(2,)]),
            QueryResult(rows=[(3,)]),
            QueryResult(rows=[]),
        )
        service = UserGroupMembersService(db)
        action = GroupMemberActionRequest(user_id=2, group_id=3)

        with (
            patch.object(
                service,
                "_group_snapshots",
                side_effect=[
                    {2: []},
                    {2: [{"id": 3, "name": "reviewers"}]},
                ],
            ),
            patch.object(service, "_record_group_changes") as record_changes,
        ):
            result = service.assign([action, action], actor_user_id=1)

        self.assertEqual([(member.user_id, member.group_id) for member in result], [(2, 3)])
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.commits, 1)
        record_changes.assert_called_once()


if __name__ == "__main__":
    unittest.main()
