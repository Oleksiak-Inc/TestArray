import unittest

from app.backend.schemas.projects.clients import ClientCreateServiceRequest
from app.backend.services.projects.clients import ClientService

from tests.backend.services._support import QueryResult, ScriptedSession


class ClientServiceTests(unittest.TestCase):
    def test_create_rolls_back_when_creator_role_is_missing(self):
        db = ScriptedSession(QueryResult(one_or_none=None))

        with self.assertRaisesRegex(ValueError, "Creator project role"):
            ClientService(db).create(
                ClientCreateServiceRequest(name="Acme", creator_id=8)
            )

        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.rollbacks, 1)
        self.assertEqual(db.commits, 0)

    def test_empty_query_does_not_run_a_database_query(self):
        db = ScriptedSession()

        self.assertEqual(ClientService(db).query([], user_id=8), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
