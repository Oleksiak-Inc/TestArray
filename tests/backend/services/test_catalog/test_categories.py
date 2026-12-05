import unittest

from app.backend.services.test_catalog.categories import CategoryService

from tests.backend.services._support import ScriptedSession


class CategoryServiceTests(unittest.TestCase):
    def test_create_requires_at_least_one_category(self):
        db = ScriptedSession()

        with self.assertRaisesRegex(ValueError, "At least one category"):
            CategoryService(db).create_many([], user_id=4)

        self.assertEqual(db.queries, [])
        self.assertEqual(db.commits, 0)

    def test_empty_query_returns_no_categories(self):
        db = ScriptedSession()

        self.assertEqual(CategoryService(db).query([], user_id=4), [])
        self.assertEqual(db.queries, [])


if __name__ == "__main__":
    unittest.main()
