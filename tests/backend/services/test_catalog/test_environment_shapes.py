import unittest

from app.backend.schemas.test_catalog.environment_shapes import EnvironmentShapeCreateRequest
from app.backend.services.test_catalog.environment_shapes import EnvironmentShapesService

from tests.backend.services._support import QueryResult, ScriptedSession


class EnvironmentShapesServiceTests(unittest.TestCase):
    def test_create_persists_a_valid_object_contract(self):
        contract = {
            "type": "object",
            "properties": {
                "region": {"type": "string", "x-mutability": "immutable"}
            },
            "additionalProperties": False,
        }
        db = ScriptedSession(QueryResult(rows=[]))

        response = EnvironmentShapesService(db).create(
            EnvironmentShapeCreateRequest(environment_shape=contract)
        )

        self.assertEqual(response.id, 1)
        self.assertEqual(response.environment_shape, contract)
        self.assertEqual(db.commits, 1)
        self.assertEqual(db.rollbacks, 0)

    def test_create_rejects_contract_that_allows_extra_properties(self):
        contract = {"type": "object", "properties": {}, "additionalProperties": True}
        db = ScriptedSession()

        with self.assertRaisesRegex(ValueError, "reject additional properties"):
            EnvironmentShapesService(db).create(
                EnvironmentShapeCreateRequest(environment_shape=contract)
            )

        self.assertEqual(db.queries, [])
        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
