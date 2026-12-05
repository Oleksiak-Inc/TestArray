import unittest
from unittest.mock import patch

from app.backend.schemas.test_execution.runs import (
    RunExecutionBuildServiceRequest,
    RunExecutionGroupRequest,
    RunEnvironmentRequest,
    RunQueryServiceRequest,
)
from app.backend.services.test_execution.runs import RunService

from tests.backend.services._support import QueryResult, ScriptedSession


class RunServiceTests(unittest.TestCase):
    def test_build_rejects_a_test_case_version_not_visible_to_user(self):
        db = ScriptedSession(QueryResult(rows=[]))
        service = RunService(db)
        request = RunExecutionBuildServiceRequest(
            user_id=8,
            environments=[RunEnvironmentRequest(data={})],
            groups=[
                RunExecutionGroupRequest(
                    environment_indices=[0],
                    test_case_version_ids=[41],
                )
            ],
        )

        with patch(
            "app.backend.services.test_execution.runs.visible_test_case_versions_query",
            return_value=QueryResult(rows=[]),
        ):
            with self.assertRaisesRegex(
                ValueError,
                "do not exist or are not visible",
            ):
                service.build_execution_data(request)

        self.assertEqual(db.commits, 0)

    def test_empty_run_query_returns_empty_without_database_access(self):
        db = ScriptedSession()
        service = RunService(db)
        request = RunQueryServiceRequest(queries=[], user_id=8, offset=0, limit=50)

        self.assertEqual(service.query(request), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
