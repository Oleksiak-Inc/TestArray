import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.backend.schemas.security.session import SessionSecret
from app.backend.services.security.session import SessionService

from tests.backend.services._support import QueryResult, ScriptedSession


class SessionServiceTests(unittest.TestCase):
    def test_revoke_ends_and_refreshes_active_session(self):
        now = datetime.now(timezone.utc)
        session = SimpleNamespace(
            id=5,
            user_id=8,
            created_at=now - timedelta(minutes=5),
            ended_at=now + timedelta(hours=2),
            expires_at=now + timedelta(hours=1),
            user_agent="browser",
            ip_address="127.0.0.1",
        )
        db = ScriptedSession(QueryResult(first=session))

        with patch("app.backend.services.security.session.hash_secret", return_value="digest"):
            response = SessionService(db).revoke(SessionSecret(session_secret="raw"))

        self.assertEqual(response.user_id, 8)
        self.assertLessEqual(session.ended_at, datetime.now(timezone.utc))
        self.assertEqual(db.commits, 1)
        self.assertEqual(db.refreshed, [session])

    def test_unknown_secret_is_invalid(self):
        db = ScriptedSession(QueryResult(first=None))

        with patch("app.backend.services.security.session.hash_secret", return_value="digest"):
            result = SessionService(db).validate(SessionSecret(session_secret="raw"))

        self.assertFalse(result.response.valid)
        self.assertIsNone(result.response.user_id)
        self.assertIsNone(result.session_id)

    def test_active_unexpired_session_is_valid(self):
        now = datetime.now(timezone.utc)
        session = SimpleNamespace(
            id=5,
            user_id=8,
            ended_at=now + timedelta(hours=2),
            expires_at=now + timedelta(hours=1),
        )
        db = ScriptedSession(QueryResult(first=(session, True)))

        with patch("app.backend.services.security.session.hash_secret", return_value="digest"):
            result = SessionService(db).validate(SessionSecret(session_secret="raw"))

        self.assertTrue(result.response.valid)
        self.assertEqual(result.response.user_id, 8)
        self.assertEqual(result.session_id, 5)


if __name__ == "__main__":
    unittest.main()
