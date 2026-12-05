import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.backend.schemas.identity.user import UserPasswordUpdateRequest
from app.backend.services.identity.user import UserService

from tests.backend.services._support import QueryResult, ScriptedSession


class UserServiceTests(unittest.TestCase):
    def test_empty_email_search_does_not_query(self):
        db = ScriptedSession()

        self.assertEqual(UserService(db).search_by_email_prefix("  "), [])
        self.assertEqual(db.queries, [])

    def test_password_update_stores_hash_and_commits(self):
        user = SimpleNamespace(
            id=5,
            first_name="Ada",
            last_name="Lovelace",
            email="ada@example.com",
            active=True,
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            last_login_at=None,
            password="old-hash",
        )
        db = ScriptedSession(QueryResult(first=user))

        with patch("app.backend.services.identity.user.PasswordHasher.hash", return_value="new-hash"):
            response = UserService(db).update_password(
                UserPasswordUpdateRequest(id=5, password="new password")
            )

        self.assertEqual(user.password, "new-hash")
        self.assertEqual(response.id, 5)
        self.assertEqual(db.commits, 1)

    def test_update_missing_user_fails_without_commit(self):
        db = ScriptedSession(QueryResult(first=None))

        with self.assertRaisesRegex(ValueError, "User not found"):
            UserService(db).update_password(
                UserPasswordUpdateRequest(id=5, password="new password")
            )

        self.assertEqual(db.commits, 0)


if __name__ == "__main__":
    unittest.main()
