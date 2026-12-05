import unittest

from app.backend.schemas.projects.project_members import (
    ProjectMemberActionRequest,
    ProjectMemberAssignmentServiceRequest,
)
from app.backend.services.projects.project_members import ProjectMembersService

from tests.backend.services._support import QueryResult, ScriptedSession


class ProjectMembersServiceTests(unittest.TestCase):
    def test_assignment_rejects_missing_project_before_other_changes(self):
        db = ScriptedSession(QueryResult(rows=[]))
        request = ProjectMemberAssignmentServiceRequest(
            actions=[
                ProjectMemberActionRequest(project_id=4, user_id=8, role_id=2)
            ],
            requester_id=8,
        )

        with self.assertRaisesRegex(ValueError, "No projects found"):
            ProjectMembersService(db).assign_users(request)

        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)

    def test_empty_assignment_is_a_no_op(self):
        db = ScriptedSession()
        request = ProjectMemberAssignmentServiceRequest(actions=[], requester_id=8)

        self.assertEqual(ProjectMembersService(db).assign_users(request), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
