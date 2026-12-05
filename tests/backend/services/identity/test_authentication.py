import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.backend.schemas.identity.authentication import LoginRequest
from app.backend.services.identity.authentication import AuthenticationService

from tests.backend.services._support import QueryResult, ScriptedSession


class AuthenticationServiceTests(unittest.TestCase):
    def test_active_user_login_creates_session(self):
        user = SimpleNamespace(id=11, active=True, password="stored-hash", last_login_at=None)
        db = ScriptedSession(QueryResult(first=user))

        with (
            patch("app.backend.services.identity.authentication.PasswordHasher.verify", return_value=True),
            patch("app.backend.services.identity.authentication.generate_secret", return_value="raw-secret"),
            patch("app.backend.services.identity.authentication.hash_secret", return_value="hashed-secret"),
        ):
            response = AuthenticationService(db).login(
                LoginRequest(email="USER@example.com", password="correct"),
                user_agent="test-agent",
                ip_address="127.0.0.1",
            )

        self.assertEqual(response.secret.session_secret, "raw-secret")
        self.assertEqual(len(db.added), 1)
        self.assertEqual(db.added[0].token, "hashed-secret")
        self.assertEqual(db.added[0].user_agent, "test-agent")
        self.assertIsInstance(user.last_login_at, datetime)
        self.assertEqual(db.commits, 1)

    def test_inactive_user_cannot_create_a_session(self):
        user = SimpleNamespace(id=11, active=False, password="stored-hash")
        db = ScriptedSession(QueryResult(first=user))

        with patch("app.backend.services.identity.authentication.PasswordHasher.verify") as verify:
            response = AuthenticationService(db).login(
                LoginRequest(email="user@example.com", password="correct"),
                user_agent=None,
                ip_address=None,
            )

        self.assertIsNone(response)
        verify.assert_not_called()
        self.assertEqual(db.added, [])
        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
