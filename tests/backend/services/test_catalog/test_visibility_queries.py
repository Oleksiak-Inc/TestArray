import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from sqlalchemy import select

from app.backend.services.test_catalog.visibility_queries import (
    get_visible_suite,
    require_suite_write,
    visible_categories_query,
    visible_test_cases_query,
    visible_test_case_versions_query,
    visible_test_suite_tip_query,
    visible_test_suites_query,
)
from app.database.model.projects.project_members import ProjectMembers

from tests.backend.services._support import QueryResult, ScriptedSession


class VisibilityQueriesTests(unittest.TestCase):
    def setUp(self):
        self.permissions = Mock()
        self.permissions.projects_with_permission.return_value = select(
            ProjectMembers.project_id
        )

    def test_visible_suite_query_filters_active_suites_and_project_scope(self):
        query = QueryResult()
        db = ScriptedSession(query)

        result = visible_test_suites_query(db, self.permissions, user_id=8)

        self.assertIs(result, query)
        self.assertEqual(len(query.filters), 1)
        self.permissions.projects_with_permission.assert_called_once()

    def test_visible_category_case_and_version_queries_join_suite_scope(self):
        categories = QueryResult()
        cases = QueryResult()
        versions = QueryResult()
        db = ScriptedSession(categories, cases, versions)

        self.assertIs(
            visible_categories_query(db, self.permissions, user_id=8),
            categories,
        )
        self.assertIs(
            visible_test_cases_query(db, self.permissions, user_id=8),
            cases,
        )
        self.assertIs(
            visible_test_case_versions_query(db, self.permissions, user_id=8),
            versions,
        )

        self.assertEqual(len(categories.joins), 1)
        self.assertEqual(categories.distinct_calls, 1)
        self.assertEqual(len(cases.joins), 2)
        self.assertEqual(cases.distinct_calls, 1)
        self.assertEqual(len(versions.joins), 3)
        self.assertEqual(versions.distinct_calls, 1)

    def test_visible_suite_tip_query_keeps_project_join_outer(self):
        query = QueryResult()
        db = ScriptedSession(query)

        result = visible_test_suite_tip_query(db, self.permissions, user_id=8)

        self.assertIs(result, query)
        self.assertEqual(len(query.joins), 4)
        self.assertEqual(len(query.outerjoins), 1)
        self.assertEqual(query.distinct_calls, 1)

    def test_get_visible_suite_locks_only_visible_active_suite(self):
        suite = SimpleNamespace(id=5)
        query = QueryResult(first=suite)
        db = ScriptedSession(query)

        self.assertIs(get_visible_suite(db, self.permissions, 5, 8), suite)
        self.assertEqual(len(query.filters), 1)

    def test_suite_write_requires_project_permission_only_for_owned_suite(self):
        shared_suite = SimpleNamespace(project_id=None)
        project_suite = SimpleNamespace(project_id=3)

        require_suite_write(shared_suite, 8, self.permissions)
        self.permissions.require_projects.assert_not_called()

        require_suite_write(project_suite, 8, self.permissions)
        self.permissions.require_projects.assert_called_once()


if __name__ == "__main__":
    unittest.main()
