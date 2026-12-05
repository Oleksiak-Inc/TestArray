import unittest
from types import SimpleNamespace

from app.backend.schemas.projects.project_roles import ProjectRoleFilterParams
from app.backend.services.projects.project_roles import ProjectRoleService

from tests.backend.services._support import QueryResult, ScriptedSession


class ProjectRoleServiceTests(unittest.TestCase):
    def test_query_maps_role_fields(self):
        db = ScriptedSession(
            QueryResult(rows=[SimpleNamespace(id=2, name="tester", description="Runs tests")])
        )

        response = ProjectRoleService(db).query([ProjectRoleFilterParams(name="tester")])

        self.assertEqual(
            [(role.id, role.name, role.description) for role in response],
            [(2, "tester", "Runs tests")],
        )

    def test_empty_query_does_not_hit_database(self):
        db = ScriptedSession()

        self.assertEqual(ProjectRoleService(db).query([]), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
