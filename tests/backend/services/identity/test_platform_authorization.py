import unittest

from app.backend.schemas.identity.platform_authorization import PlatformAuthorizationRequest
from app.backend.services.identity.platform_authorization import PlatformAuthorizationService

from tests.backend.services._support import QueryResult, ScriptedSession


class PlatformAuthorizationServiceTests(unittest.TestCase):
    def test_permissions_for_user_returns_sorted_effective_codes(self):
        db = ScriptedSession(QueryResult(rows=[("project.read",), ("user.activate",)]))

        permissions = PlatformAuthorizationService(db).permissions_for_user(8)

        self.assertEqual(permissions, ["project.read", "user.activate"])

    def test_has_permission_reports_absence(self):
        db = ScriptedSession(QueryResult(first=None))

        response = PlatformAuthorizationService(db).has_permission(
            PlatformAuthorizationRequest(
                user_id=8,
                permission_code="user.activate",
            )
        )

        self.assertFalse(response.has_permission)
        self.assertEqual(response.user_id, 8)


if __name__ == "__main__":
    unittest.main()
