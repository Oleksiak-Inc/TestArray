import unittest

from sqlalchemy import select

from app.backend.schemas.test_execution.runs import ExecutionGetServiceRequest
from app.backend.services.test_execution.executions import ExecutionService
from app.database.model.projects.project_members import ProjectMembers

from tests.backend.services._support import QueryResult, ScriptedSession


class ExecutionServiceTests(unittest.TestCase):
    def test_get_returns_empty_for_execution_not_visible_to_user(self):
        db = ScriptedSession(
            QueryResult(),
            QueryResult(first=None),
        )
        service = ExecutionService(db)
        service.project_permission_queries.projects_with_permission = lambda **kwargs: select(
            ProjectMembers.project_id
        )

        response = service.get(
            ExecutionGetServiceRequest(execution_id=12, user_id=8)
        )

        self.assertEqual(response, [])
        self.assertEqual(len(db.queries), 2)


if __name__ == "__main__":
    unittest.main()
