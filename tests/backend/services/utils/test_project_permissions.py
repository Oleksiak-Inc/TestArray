import unittest

from app.backend.library.permissions_library import ProjectPermission
from app.backend.services.utils.project_permissions import (
    ProjectPermissionDenied,
    ProjectPermissionQueries,
)

from tests.backend.services._support import QueryResult, ScriptedSession


class ProjectPermissionQueriesTests(unittest.TestCase):
    def test_projects_with_permission_joins_members_roles_and_permissions(self):
        query = QueryResult(rows=[(2,), (5,)])
        db = ScriptedSession(query)

        result = ProjectPermissionQueries(db).projects_with_permission(
            user_id=8,
            permission=ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        )

        self.assertIs(result, query)
        self.assertEqual(len(query.joins), 3)
        self.assertEqual(len(query.filters), 1)

    def test_require_projects_allows_requested_projects_with_permission(self):
        db = ScriptedSession(QueryResult(rows=[(2,), (5,)]))

        ProjectPermissionQueries(db).require_projects(
            {2, 5},
            user_id=8,
            permission=ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        )

    def test_require_projects_rejects_missing_permission(self):
        db = ScriptedSession(QueryResult(rows=[(2,)]))

        with self.assertRaises(ProjectPermissionDenied):
            ProjectPermissionQueries(db).require_projects(
                {2, 5},
                user_id=8,
                permission=ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
            )

    def test_empty_project_set_needs_no_query(self):
        db = ScriptedSession()

        ProjectPermissionQueries(db).require_projects(
            set(),
            user_id=8,
            permission=ProjectPermission.PROJECT_MEMBER_WRITE_SCOPED,
        )

        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
