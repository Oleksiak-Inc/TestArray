from sqlalchemy import and_, or_, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_catalog.categories import (
    CategoryCreateRequest,
    CategoryFilterParams,
    CategoryResponse,
)
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.backend.services.test_catalog.visibility_queries import (
    get_visible_suite,
    require_suite_write,
    visible_categories_query,
)
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites


class CategoryService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def create_many(
        self,
        requests: list[CategoryCreateRequest],
        *,
        user_id: int,
    ) -> list[CategoryResponse]:
        if not requests:
            raise ValueError("At least one category is required.")
        suite_ids = {request.test_suite_id for request in requests}
        if len(suite_ids) != 1:
            raise ValueError("All categories must belong to the same test suite.")

        suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            suite_ids.pop(),
            user_id,
        )
        require_suite_write(suite, user_id, self.project_permission_queries)
        names = [request.name.strip() for request in requests]
        if any(not name for name in names):
            raise ValueError("Category names cannot be empty.")
        if len(set(names)) != len(names):
            raise ValueError("Category names must be unique within the request.")
        existing_names = {
            name
            for (name,) in self.db.query(Categories.name)
            .filter(
                Categories.test_suite_id == suite.id,
                Categories.name.in_(names),
            )
            .all()
        }
        if existing_names:
            raise ValueError(
                "A category with this name already exists in the suite: "
                + ", ".join(sorted(existing_names))
            )

        categories = [
            Categories(test_suite_id=suite.id, name=name) for name in names
        ]
        try:
            self.db.add_all(categories)
            self.db.commit()
            for category in categories:
                self.db.refresh(category)
        except IntegrityError as exc:
            self.db.rollback()
            conflicting_names = {
                name
                for (name,) in self.db.query(Categories.name)
                .filter(
                    Categories.test_suite_id == suite.id,
                    Categories.name.in_(names),
                )
                .all()
            }
            if conflicting_names:
                raise ValueError(
                    "A category with this name already exists in the suite: "
                    + ", ".join(sorted(conflicting_names))
                ) from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        return [
            CategoryResponse(
                id=category.id,
                test_suite_id=suite.id,
                test_suite_name=suite.name,
                name=category.name,
            )
            for category in categories
        ]

    def query(
        self,
        queries: list[CategoryFilterParams],
        *,
        user_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CategoryResponse]:
        if not queries:
            return []

        alternatives = []
        for request in queries:
            conditions = []
            if request.id is not None:
                conditions.append(Categories.id == request.id)
            if request.test_suite_id is not None:
                conditions.append(Categories.test_suite_id == request.test_suite_id)
            if request.test_suite_name is not None:
                conditions.append(TestSuites.name == request.test_suite_name)
            if request.name is not None:
                conditions.append(Categories.name == request.name)
            alternatives.append(and_(*conditions) if conditions else true())

        rows = (
            visible_categories_query(
                self.db,
                self.project_permission_queries,
                user_id,
            )
            .filter(or_(*alternatives))
            .with_entities(Categories, TestSuites.name)
            .order_by(Categories.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            CategoryResponse(
                id=category.id,
                test_suite_id=category.test_suite_id,
                test_suite_name=suite_name,
                name=category.name,
            )
            for category, suite_name in rows
        ]

    def delete(self, category_id: int, *, user_id: int) -> CategoryResponse:
        category_id_query = (
            visible_categories_query(
                self.db,
                self.project_permission_queries,
                user_id,
            )
            .filter(Categories.id == category_id)
        )
        if category_id_query.first() is None:
            raise ValueError("Category does not exist or is not visible.")
        category = (
            self.db.query(Categories)
            .filter(Categories.id == category_id)
            .with_for_update()
            .first()
        )
        if category is None:
            raise ValueError("Category does not exist or is not visible.")
        suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            category.test_suite_id,
            user_id,
        )
        require_suite_write(suite, user_id, self.project_permission_queries)
        if (
            self.db.query(TestCases.id)
            .filter(TestCases.category_id == category.id)
            .first()
            is not None
        ):
            raise ValueError("A category containing test cases cannot be deleted.")
        response = CategoryResponse(
            id=category.id,
            test_suite_id=category.test_suite_id,
            test_suite_name=suite.name,
            name=category.name,
        )
        try:
            self.db.delete(category)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return response
