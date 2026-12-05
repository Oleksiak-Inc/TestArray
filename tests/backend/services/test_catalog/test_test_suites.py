import unittest

from app.backend.schemas.test_catalog.test_suites import TestSuiteCreateServiceRequest
from app.backend.services.test_catalog.test_suites import TestSuiteService

from tests.backend.services._support import QueryResult, ScriptedSession


class TestSuiteServiceTests(unittest.TestCase):
    def test_create_rejects_missing_project(self):
        db = ScriptedSession(QueryResult(first=None))

        with self.assertRaisesRegex(ValueError, "Project does not exist"):
            TestSuiteService(db).create(
                TestSuiteCreateServiceRequest(
                    name="Checkout",
                    project_id=22,
                    user_id=8,
                )
            )

        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)

    def test_empty_query_does_not_run_database_query(self):
        db = ScriptedSession()

        self.assertEqual(TestSuiteService(db).query([], user_id=8), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
