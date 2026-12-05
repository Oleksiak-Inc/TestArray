import unittest

from app.backend.services.identity.platform_admin_audit import record_platform_admin_audit


class PlatformAdminAuditTests(unittest.TestCase):
    def test_records_supplied_audit_fields_without_committing(self):
        session = type("Session", (), {"added": [], "add": lambda self, row: self.added.append(row)})()

        record_platform_admin_audit(
            session,
            action="user_activated",
            actor_user_id=2,
            target_user_id=9,
            before_state={"active": False},
            after_state={"active": True},
        )

        audit = session.added[0]
        self.assertEqual(audit.action, "user_activated")
        self.assertEqual(audit.actor_user_id, 2)
        self.assertEqual(audit.target_user_id, 9)
        self.assertEqual(audit.before_state, {"active": False})
        self.assertEqual(audit.after_state, {"active": True})


if __name__ == "__main__":
    unittest.main()
