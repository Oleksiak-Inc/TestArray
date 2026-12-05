import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.backend.schemas.test_catalog.test_cases import TestCaseCreateServiceRequest
from app.backend.services.test_catalog.test_cases import TestCaseService

from tests.backend.services._support import ScriptedSession


class TestCaseServiceTests(unittest.TestCase):
    def test_create_checks_references_then_persists_initial_version(self):
        db = ScriptedSession()
        service = TestCaseService(db)
        category = SimpleNamespace(id=3, test_suite_id=5)
        suite = SimpleNamespace(id=5, name="Checkout")
        expected = object()
        service.get_visible_category = Mock(return_value=category)
        service.require_status_set = Mock()
        service.require_environment_shape = Mock()
        service.case_response = Mock(return_value=expected)

        with (
            patch(
                "app.backend.services.test_catalog.test_cases.get_visible_suite",
                return_value=suite,
            ),
            patch(
                "app.backend.services.test_catalog.test_cases.require_suite_write"
            ) as require_write,
        ):
            result = service.create(
                TestCaseCreateServiceRequest(
                    category_id=3,
                    status_set_id=7,
                    user_id=8,
                    initial_version={"name": "Valid discount", "environment_shape_id": 9},
                )
            )

        self.assertIs(result, expected)
        self.assertEqual(len(db.added), 2)
        self.assertEqual(db.added[1].test_case_id, db.added[0].id)
        service.require_status_set.assert_called_once_with(7)
        service.require_environment_shape.assert_called_once_with(9)
        require_write.assert_called_once()
        self.assertEqual(db.commits, 1)

    def test_empty_query_does_not_run_database_query(self):
        db = ScriptedSession()

        self.assertEqual(TestCaseService(db).query([], user_id=8), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
