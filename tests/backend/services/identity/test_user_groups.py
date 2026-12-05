import unittest
from types import SimpleNamespace

from app.backend.schemas.identity.user_groups import UserGroupFilterParams
from app.backend.services.identity.user_groups import UserGroupsService

from tests.backend.services._support import QueryResult, ScriptedSession


class UserGroupsServiceTests(unittest.TestCase):
    def test_query_includes_group_permission_summaries(self):
        group = SimpleNamespace(id=4, name="reviewers")
        db = ScriptedSession(
            QueryResult(rows=[group]),
            QueryResult(
                rows=[
                    SimpleNamespace(
                        group_id=4,
                        code="execution.read",
                        description="Read executions",
                    )
                ]
            ),
        )

        response = UserGroupsService(db).query(
            [UserGroupFilterParams(name="reviewers")]
        )

        self.assertEqual(len(response), 1)
        self.assertEqual(response[0].name, "reviewers")
        self.assertEqual(response[0].permissions[0].code, "execution.read")

    def test_empty_filters_return_empty_without_query(self):
        db = ScriptedSession()

        self.assertEqual(UserGroupsService(db).query([]), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
