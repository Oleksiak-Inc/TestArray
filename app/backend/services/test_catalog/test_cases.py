from sqlalchemy import and_, exists, or_, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload

from app.backend.schemas.test_catalog.test_case_versions import (
    TestCaseRollbackServiceRequest,
    TestCaseVersionResponse,
    TestCaseVersionUpdateServiceRequest,
)
from app.backend.schemas.test_catalog.test_cases import (
    TestCaseCategoryUpdateServiceRequest,
    TestCaseCreateServiceRequest,
    TestCaseDeleteServiceRequest,
    TestCaseDeleteResponse,
    TestCaseForkServiceRequest,
    TestCaseQueryFilterParams,
    TestCaseQueryResponse,
    TestCaseVersionDeleteServiceRequest,
    TestCaseVersionDeleteResponse,
)
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.backend.services.test_catalog.visibility_queries import (
    get_visible_suite,
    require_case_write,
    require_suite_write,
    visible_categories_query,
    visible_test_case_versions_query,
    visible_test_cases_query,
)
from app.database.model.projects.projects import Projects
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.environment_shapes import EnvironmentShapes
from app.database.model.test_catalog.status_sets import StatusSets
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites
from app.database.model.test_execution.executions import Executions


class TestCaseService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def create(self, request: TestCaseCreateServiceRequest) -> TestCaseQueryResponse:
        category = self.get_visible_category(request.category_id, request.user_id)
        suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            category.test_suite_id,
            request.user_id,
        )
        require_suite_write(suite, request.user_id, self.project_permission_queries)
        self.require_status_set(request.status_set_id)
        version_request = request.initial_version
        self.require_environment_shape(version_request.environment_shape_id)

        test_case = TestCases(category_id=category.id)
        try:
            self.db.add(test_case)
            self.db.flush()
            version = TestCaseVersions(
                test_case_id=test_case.id,
                created_by=request.user_id,
                status_set_id=request.status_set_id,
                environment_shape_id=version_request.environment_shape_id,
                name=version_request.name,
                description=version_request.description,
                steps=version_request.steps,
                expected_result=version_request.expected_result,
            )
            self.db.add(version)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.case_response(test_case.id, request.user_id)

    def query(
        self,
        queries: list[TestCaseQueryFilterParams],
        *,
        user_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TestCaseQueryResponse]:
        if not queries:
            return []

        child = aliased(TestCaseVersions)
        filters = {
            "test_case_id": TestCases.id,
            "test_suite_id": TestSuites.id,
            "test_suite_name": TestSuites.name,
            "project_id": TestSuites.project_id,
            "category_id": Categories.id,
            "status_set_id": StatusSets.id,
            "environment_shape_id": TestCaseVersions.environment_shape_id,
            "project_name": Projects.name,
            "category_name": Categories.name,
            "status_set_name": StatusSets.name,
            "version_name": TestCaseVersions.name,
            "description": TestCaseVersions.description,
            "steps": TestCaseVersions.steps,
            "expected_result": TestCaseVersions.expected_result,
        }
        alternatives = []
        for request in queries:
            conditions = []
            for field, column in filters.items():
                value = getattr(request, field)
                if value is None:
                    continue
                if isinstance(value, str):
                    escaped_value = (
                        value.replace("\\", "\\\\")
                        .replace("%", "\\%")
                        .replace("_", "\\_")
                    )
                    conditions.append(
                        column.ilike(f"%{escaped_value}%", escape="\\")
                    )
                else:
                    conditions.append(column == value)
            alternatives.append(and_(*conditions) if conditions else true())

        tip_rows = (
            self.db.query(
                TestCases,
                Categories,
                TestSuites,
                Projects,
                TestCaseVersions,
                StatusSets,
            )
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .outerjoin(Projects, Projects.id == TestSuites.project_id)
            .join(
                TestCaseVersions,
                TestCaseVersions.test_case_id == TestCases.id,
            )
            .join(StatusSets, StatusSets.id == TestCaseVersions.status_set_id)
            .filter(
                TestCases.id.in_(
                    visible_test_cases_query(
                        self.db,
                        self.project_permission_queries,
                        user_id,
                    ).with_entities(
                        TestCases.id
                    )
                ),
                ~exists().where(
                    and_(
                        child.test_case_id == TestCaseVersions.test_case_id,
                        child.parent_version_id == TestCaseVersions.id,
                    )
                ),
                or_(*alternatives),
            )
            .options(joinedload(TestCaseVersions.environment_shape))
            .order_by(TestCases.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        case_ids = [case.id for case, *_ in tip_rows]
        histories = (
            self.db.query(TestCaseVersions)
            .options(joinedload(TestCaseVersions.environment_shape))
            .filter(TestCaseVersions.test_case_id.in_(case_ids))
            .order_by(TestCaseVersions.test_case_id, TestCaseVersions.id)
            .all()
            if case_ids
            else []
        )
        versions_by_case: dict[int, list[TestCaseVersionResponse]] = {
            case_id: [] for case_id in case_ids
        }
        for version in histories:
            versions_by_case[version.test_case_id].append(
                self.version_response(version)
            )

        return [
            TestCaseQueryResponse(
                id=test_case.id,
                test_suite_id=suite.id,
                test_suite_name=suite.name,
                project_id=suite.project_id,
                project_name=project.name if project is not None else None,
                category_id=category.id,
                category_name=category.name,
                status_set_id=status_set.id,
                status_set_name=status_set.name,
                tip_version=self.version_response(tip),
                versions=self.ordered_responses(
                    versions_by_case[test_case.id]
                ),
            )
            for (
                test_case,
                category,
                suite,
                project,
                tip,
                status_set,
            ) in tip_rows
        ]

    def edit_version(
        self,
        request: TestCaseVersionUpdateServiceRequest,
    ) -> TestCaseVersionResponse:
        test_case = self.get_visible_case(request.test_case_id, request.user_id)
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        parent = self.get_tip(test_case.id)
        if parent is None or parent.id != request.parent_version_id:
            raise ValueError("Only the current test case version can be edited.")

        status_set_id = self.requested_reference(
            request,
            "status_set_id",
            parent.status_set_id,
        )
        environment_shape_id = (
            request.environment_shape_id
            if "environment_shape_id" in request.model_fields_set
            else parent.environment_shape_id
        )
        self.require_status_set(status_set_id)
        self.require_environment_shape(environment_shape_id)
        editable_fields = ("name", "description", "steps", "expected_result")
        version_values = {
            field: (
                getattr(request, field)
                if field in request.model_fields_set
                else getattr(parent, field)
            )
            for field in editable_fields
        }

        try:
            if self.case_has_executions(test_case.id):
                version = TestCaseVersions(
                    test_case_id=test_case.id,
                    created_by=request.user_id,
                    parent_version_id=parent.id,
                    status_set_id=status_set_id,
                    environment_shape_id=environment_shape_id,
                    release_ready=parent.release_ready,
                    **version_values,
                )
                self.db.add(version)
                self.db.flush()
            else:
                parent.status_set_id = status_set_id
                parent.environment_shape_id = environment_shape_id
                for field, value in version_values.items():
                    setattr(parent, field, value)
                version = parent
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            current_tip = self.get_tip(test_case.id)
            if current_tip is None or current_tip.id != parent.id:
                raise ValueError(
                    "Only the current test case version can be edited."
                ) from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        return self.version_response(version)

    def update_category(
        self,
        request: TestCaseCategoryUpdateServiceRequest,
    ) -> TestCaseQueryResponse:
        test_case = self.get_visible_case(request.test_case_id, request.user_id)
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        if self.case_has_executions(test_case.id):
            raise ValueError(
                "A test case with executions cannot change category; fork it instead."
            )
        destination = self.get_visible_category(
            request.category_id,
            request.user_id,
        )
        destination_suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            destination.test_suite_id,
            request.user_id,
        )
        require_suite_write(
            destination_suite,
            request.user_id,
            self.project_permission_queries,
        )
        try:
            test_case.category_id = destination.id
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.case_response(test_case.id, request.user_id)

    def fork(self, request: TestCaseForkServiceRequest) -> TestCaseQueryResponse:
        source_case_id = (
            self.db.query(TestCaseVersions.test_case_id)
            .filter(TestCaseVersions.id == request.source_version_id)
            .scalar()
        )
        if source_case_id is None:
            raise ValueError("Source version does not exist or is not visible.")
        locked_source_case_id = (
            self.db.query(TestCases.id)
            .filter(TestCases.id == source_case_id)
            .with_for_update()
            .scalar()
        )
        if locked_source_case_id is None:
            raise ValueError("Source version does not exist or is not visible.")
        source = (
            visible_test_case_versions_query(
                self.db,
                self.project_permission_queries,
                request.user_id,
            )
            .filter(TestCaseVersions.id == request.source_version_id)
            .options(joinedload(TestCaseVersions.environment_shape))
            .first()
        )
        if source is None:
            raise ValueError("Source version does not exist or is not visible.")
        destination = self.get_visible_category(
            request.category_id,
            request.user_id,
        )
        destination_suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            destination.test_suite_id,
            request.user_id,
        )
        require_suite_write(
            destination_suite,
            request.user_id,
            self.project_permission_queries,
        )
        test_case = TestCases(category_id=destination.id)
        try:
            self.db.add(test_case)
            self.db.flush()
            version = TestCaseVersions(
                test_case_id=test_case.id,
                created_by=request.user_id,
                copied_from_version_id=source.id,
                status_set_id=source.status_set_id,
                environment_shape_id=source.environment_shape_id,
                release_ready=source.release_ready,
                name=source.name,
                description=source.description,
                steps=source.steps,
                expected_result=source.expected_result,
            )
            self.db.add(version)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.case_response(test_case.id, request.user_id)

    def rollback(
        self,
        request: TestCaseRollbackServiceRequest,
    ) -> TestCaseVersionResponse:
        test_case = self.get_visible_case(request.test_case_id, request.user_id)
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        history = self.ordered_history(request.test_case_id)
        version_ids = [version.id for version in history]
        if request.version_id not in version_ids:
            raise ValueError("Version does not belong to this test case.")
        target_index = version_ids.index(request.version_id)
        if target_index == len(history) - 1:
            raise ValueError("The requested version is already the current tip.")

        tip = history[-1]
        descendants = history[target_index + 1 :]
        has_executions = self.versions_have_executions(
            [version.id for version in descendants]
        )
        has_forks = self.versions_have_forks(
            [version.id for version in descendants]
        )
        try:
            if has_executions or has_forks:
                target = history[target_index]
                restored = TestCaseVersions(
                    test_case_id=test_case.id,
                    created_by=request.user_id,
                    parent_version_id=tip.id,
                    status_set_id=target.status_set_id,
                    environment_shape_id=target.environment_shape_id,
                    release_ready=target.release_ready,
                    name=target.name,
                    description=target.description,
                    steps=target.steps,
                    expected_result=target.expected_result,
                )
                self.db.add(restored)
                self.db.flush()
                response_version = restored
            else:
                for version in reversed(descendants):
                    self.db.delete(version)
                response_version = history[target_index]
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return self.version_response(response_version)

    def delete_version(
        self,
        request: TestCaseVersionDeleteServiceRequest,
    ) -> TestCaseVersionDeleteResponse:
        test_case = self.get_visible_case(request.test_case_id, request.user_id)
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        tip = self.get_tip(test_case.id)
        if tip is None or tip.id != request.version_id:
            raise ValueError("Only the current test case version can be deleted.")
        if tip.parent_version_id is None:
            raise ValueError("A test case must retain at least one version.")
        if self.versions_have_executions([request.version_id]):
            raise ValueError(
                "A test case version used by an execution cannot be deleted."
            )
        if self.versions_have_forks([request.version_id]):
            raise ValueError(
                "A test case version referenced by a fork cannot be deleted."
            )
        try:
            self.db.delete(tip)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return TestCaseVersionDeleteResponse(
            test_case_id=request.test_case_id,
            deleted_version_id=request.version_id,
        )

    def delete(
        self,
        request: TestCaseDeleteServiceRequest,
    ) -> TestCaseDeleteResponse:
        test_case = self.get_visible_case(request.test_case_id, request.user_id)
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        if self.case_has_executions(test_case.id):
            raise ValueError("A test case with executions cannot be deleted.")
        history = self.ordered_history(test_case.id)
        if self.versions_have_forks([version.id for version in history]):
            raise ValueError(
                "A test case referenced by a fork cannot be deleted."
            )
        try:
            for version in history:
                self.db.delete(version)
            self.db.delete(test_case)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return TestCaseDeleteResponse(test_case_id=request.test_case_id)

    def get_visible_case(self, test_case_id: int, user_id: int) -> TestCases:
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            user_id,
        ).with_entities(
            TestCases.id
        )
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        return test_case

    def get_visible_category(self, category_id: int, user_id: int) -> Categories:
        visible_category_ids = visible_categories_query(
            self.db,
            self.project_permission_queries,
            user_id,
        ).with_entities(
            Categories.id
        )
        category = (
            self.db.query(Categories)
            .filter(
                Categories.id == category_id,
                Categories.id.in_(visible_category_ids),
            )
            .with_for_update()
            .first()
        )
        if category is None:
            raise ValueError("Category does not exist or is not visible.")
        return category

    def case_response(self, test_case_id: int, user_id: int) -> TestCaseQueryResponse:
        responses = self.query(
            [TestCaseQueryFilterParams(test_case_id=test_case_id)],
            user_id=user_id,
            limit=1,
        )
        if not responses:
            raise ValueError("Test case does not exist or is not visible.")
        return responses[0]

    def require_status_set(self, status_set_id: int) -> None:
        if self.db.get(StatusSets, status_set_id) is None:
            raise ValueError(f"Status set does not exist: {status_set_id}")

    def require_environment_shape(
        self,
        environment_shape_id: int | None,
    ) -> None:
        if (
            environment_shape_id is not None
            and self.db.get(EnvironmentShapes, environment_shape_id) is None
        ):
            raise ValueError(
                f"Environment shape does not exist: {environment_shape_id}"
            )

    def get_tip(self, test_case_id: int) -> TestCaseVersions | None:
        child = aliased(TestCaseVersions)
        return (
            self.db.query(TestCaseVersions)
            .filter(
                TestCaseVersions.test_case_id == test_case_id,
                ~exists().where(
                    and_(
                        child.test_case_id == TestCaseVersions.test_case_id,
                        child.parent_version_id == TestCaseVersions.id,
                    )
                ),
            )
            .one_or_none()
        )

    def ordered_history(self, test_case_id: int) -> list[TestCaseVersions]:
        versions = (
            self.db.query(TestCaseVersions)
            .options(joinedload(TestCaseVersions.environment_shape))
            .filter(TestCaseVersions.test_case_id == test_case_id)
            .all()
        )
        children_by_parent: dict[int | None, list[TestCaseVersions]] = {}
        for version in versions:
            children_by_parent.setdefault(version.parent_version_id, []).append(
                version
            )
        roots = children_by_parent.get(None, [])
        if len(roots) != 1 or any(
            len(children) > 1 for children in children_by_parent.values()
        ):
            raise ValueError("Test case version history is not linear.")
        ordered: list[TestCaseVersions] = []
        current: TestCaseVersions | None = roots[0]
        while current is not None:
            ordered.append(current)
            children = children_by_parent.get(current.id, [])
            current = children[0] if children else None
        if len(ordered) != len(versions):
            raise ValueError("Test case version history is not a single chain.")
        return ordered

    def versions_have_executions(self, version_ids: list[int]) -> bool:
        return bool(
            version_ids
            and self.db.query(Executions.id)
            .filter(Executions.test_case_version_id.in_(version_ids))
            .first()
        )

    def case_has_executions(self, test_case_id: int) -> bool:
        return (
            self.db.query(Executions.id)
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .filter(TestCaseVersions.test_case_id == test_case_id)
            .first()
            is not None
        )

    def versions_have_forks(self, version_ids: list[int]) -> bool:
        return (
            self.db.query(TestCaseVersions.id)
            .filter(TestCaseVersions.copied_from_version_id.in_(version_ids))
            .first()
            is not None
            if version_ids
            else False
        )

    @staticmethod
    def requested_reference(
        request: TestCaseVersionUpdateServiceRequest,
        field: str,
        current_value: int,
    ) -> int:
        value = getattr(request, field)
        if field not in request.model_fields_set:
            return current_value
        if value is None:
            raise ValueError(f"{field} cannot be null.")
        return value

    @staticmethod
    def version_response(
        version: TestCaseVersions,
    ) -> TestCaseVersionResponse:
        return TestCaseVersionResponse(
            id=version.id,
            test_case_id=version.test_case_id,
            created_by=version.created_by,
            status_set_id=version.status_set_id,
            environment_shape_id=version.environment_shape_id,
            environment_shape=(
                version.environment_shape.environment_shape
                if version.environment_shape is not None
                else None
            ),
            release_ready=version.release_ready,
            parent_version_id=version.parent_version_id,
            copied_from_version_id=version.copied_from_version_id,
            name=version.name,
            description=version.description,
            steps=version.steps,
            expected_result=version.expected_result,
            created_at=version.created_at,
        )

    @staticmethod
    def ordered_responses(
        versions: list[TestCaseVersionResponse],
    ) -> list[TestCaseVersionResponse]:
        by_parent: dict[int | None, list[TestCaseVersionResponse]] = {}
        for version in versions:
            by_parent.setdefault(version.parent_version_id, []).append(version)
        roots = by_parent.get(None, [])
        if len(roots) != 1 or any(
            len(children) > 1 for children in by_parent.values()
        ):
            raise ValueError("Test case version history is not linear.")
        ordered: list[TestCaseVersionResponse] = []
        current: TestCaseVersionResponse | None = roots[0]
        while current is not None:
            ordered.append(current)
            children = by_parent.get(current.id, [])
            current = children[0] if children else None
        if len(ordered) != len(versions):
            raise ValueError("Test case version history is not a single chain.")
        return ordered
