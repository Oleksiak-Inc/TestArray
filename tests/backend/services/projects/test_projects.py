import unittest

from app.backend.schemas.projects.projects import ProjectCreateServiceRequest
from app.backend.services.projects.projects import ProjectService

from tests.backend.services._support import QueryResult, ScriptedSession


class ProjectServiceTests(unittest.TestCase):
    def test_create_rolls_back_if_creator_role_is_missing(self):
        db = ScriptedSession(QueryResult(one_or_none=None))

        with self.assertRaisesRegex(ValueError, "Creator project role"):
            ProjectService(db).create(
                ProjectCreateServiceRequest(
                    name="Migration",
                    client_id=3,
                    creator_id=8,
                )
            )

        self.assertEqual(db.rollbacks, 1)
        self.assertEqual(db.commits, 0)
        self.assertEqual(db.added, [])

    def test_empty_project_query_does_not_hit_database(self):
        db = ScriptedSession()

        self.assertEqual(ProjectService(db).query([], user_id=8), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
