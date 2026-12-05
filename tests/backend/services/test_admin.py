import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.backend.schemas.identity.user import UserActivationRequest
from app.backend.services.admin import AdminService

from tests.backend.services._support import QueryResult, ScriptedSession


class AdminServiceTests(unittest.TestCase):
    def test_activate_user_updates_state_and_audits_change(self):
        user = SimpleNamespace(id=7, active=False)
        db = ScriptedSession(QueryResult(first=user))

        with patch("app.backend.services.admin.record_platform_admin_audit") as audit:
            response = AdminService(db).activate_user(
                UserActivationRequest(email="user@example.com"),
                actor_user_id=3,
            )

        self.assertTrue(response.success)
        self.assertTrue(user.active)
        self.assertEqual(db.commits, 1)
        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs["action"], "user_activated")

    def test_deactivate_user_ends_sessions_and_audits_change(self):
        user = SimpleNamespace(id=7, active=True)
        session = SimpleNamespace(
            user_id=7,
            ended_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
            expires_at=None,
        )
        db = ScriptedSession(
            QueryResult(first=user),
            QueryResult(rows=[session]),
        )

        with patch("app.backend.services.admin.record_platform_admin_audit") as audit:
            response = AdminService(db).deactivate_user(
                UserActivationRequest(email="user@example.com"),
                actor_user_id=3,
            )

        self.assertTrue(response.success)
        self.assertFalse(user.active)
        self.assertEqual(session.ended_at, session.expires_at)
        self.assertEqual(db.commits, 1)
        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs["action"], "user_deactivated")

    def test_activation_of_unknown_user_fails_without_commit(self):
        db = ScriptedSession(QueryResult(first=None))

        with self.assertRaisesRegex(ValueError, "User not found"):
            AdminService(db).activate_user(
                UserActivationRequest(email="missing@example.com"),
                actor_user_id=3,
            )

        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
