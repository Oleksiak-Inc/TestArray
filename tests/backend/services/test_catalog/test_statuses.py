import unittest

from app.backend.schemas.test_catalog.status_sets import StatusSetCreateRequest
from app.backend.schemas.test_catalog.statuses import StatusPopulateRequest
from app.backend.services.test_catalog.statuses import StatusesService

from tests.backend.services._support import QueryResult, ScriptedSession


class StatusesServiceTests(unittest.TestCase):
    def test_create_keeps_first_duplicate_status_name(self):
        db = ScriptedSession(QueryResult(first=None))
        request = StatusSetCreateRequest(
            name="Lifecycle",
            statuses=[
                {"name": "Ready", "description": "Original"},
                {"name": "Ready", "description": "Duplicate"},
            ],
        )

        response = StatusesService(db).create(request)

        self.assertEqual(len(response), 1)
        self.assertEqual(response[0].status_name, "Ready")
        self.assertEqual(response[0].status_description, "Original")
        self.assertEqual(len(db.added_many), 1)
        self.assertEqual(db.commits, 1)

    def test_missing_status_set_during_population_fails_without_commit(self):
        db = ScriptedSession(QueryResult(first=None))

        with self.assertRaisesRegex(ValueError, "Status set does not exist"):
            StatusesService(db).populate(
                StatusPopulateRequest(
                    status_set_id=9,
                    statuses=[{"name": "Ready"}],
                )
            )

        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
