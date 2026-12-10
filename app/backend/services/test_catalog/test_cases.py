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
    TestCaseCreateManyServiceRequest,
    TestCaseCreateServiceRequest,
    TestCaseDeleteServiceRequest,
    TestCaseDeleteResponse,
    TestCaseForkServiceRequest,
    TestCaseQueryFilterParams,
    TestCaseQueryServiceRequest,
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
        return self.create_many(
            TestCaseCreateManyServiceRequest(
                requests=[request],
                user_id=request.user_id,
            )
        )[0]

    def create_many(
        self,
        request: TestCaseCreateManyServiceRequest,
    ) -> list[TestCaseQueryResponse]:
        if not request.requests:
            raise ValueError("At least one test case is required.")

        try:
            visible_category_ids = visible_categories_query(
                self.db,
                self.project_permission_queries,
                request.user_id,
            ).with_entities(Categories.id)
            requested_category_ids = {
                item.category_id for item in request.requests
            }
            categories = (
                self.db.query(Categories)
                .filter(
                    Categories.id.in_(requested_category_ids),
                    Categories.id.in_(visible_category_ids),
                )
                .order_by(Categories.id)
                .with_for_update()
                .all()
            )
            categories_by_id = {category.id: category for category in categories}
            for item in request.requests:
                if item.category_id not in categories_by_id:
                    raise ValueError("Category does not exist or is not visible.")

            suite_ids = sorted(
                {category.test_suite_id for category in categories}
            )
            suites = {
                suite_id: get_visible_suite(
                    self.db,
                    self.project_permission_queries,
                    suite_id,
                    request.user_id,
                )
                for suite_id in suite_ids
            }
            for suite in suites.values():
                require_suite_write(
                    suite,
                    request.user_id,
                    self.project_permission_queries,
                )

            requested_status_set_ids = {
                item.status_set_id for item in request.requests
            }
            existing_status_set_ids = {
                status_set_id
                for (status_set_id,) in self.db.query(StatusSets.id)
                .filter(StatusSets.id.in_(requested_status_set_ids))
                .all()
            }
            for item in request.requests:
                if item.status_set_id not in existing_status_set_ids:
                    raise ValueError(
                        f"Status set does not exist: {item.status_set_id}"
                    )

            requested_shape_ids = {
                item.initial_version.environment_shape_id
                for item in request.requests
                if item.initial_version.environment_shape_id is not None
            }
            existing_shape_ids = {
                shape_id
                for (shape_id,) in self.db.query(EnvironmentShapes.id)
                .filter(EnvironmentShapes.id.in_(requested_shape_ids))
                .all()
            }
            for item in request.requests:
                shape_id = item.initial_version.environment_shape_id
                if shape_id is not None and shape_id not in existing_shape_ids:
                    raise ValueError(f"Environment shape does not exist: {shape_id}")

            test_cases = [
                TestCases(category_id=categories_by_id[item.category_id].id)
                for item in request.requests
            ]
            self.db.add_all(test_cases)
            self.db.flush()

            versions = [
                TestCaseVersions(
                    test_case_id=test_case.id,
                    created_by=request.user_id,
                    status_set_id=item.status_set_id,
                    environment_shape_id=item.initial_version.environment_shape_id,
                    name=item.initial_version.name,
                    description=item.initial_version.description,
                    steps=item.initial_version.steps,
                    expected_result=item.initial_version.expected_result,
                )
                for test_case, item in zip(test_cases, request.requests)
            ]
            self.db.add_all(versions)
            self.db.flush()

            case_ids = [test_case.id for test_case in test_cases]
            responses_by_id: dict[int, TestCaseQueryResponse] = {}
            for offset in range(0, len(case_ids), 500):
                page_ids = case_ids[offset : offset + 500]
                page = self.query(
                    TestCaseQueryServiceRequest(
                        queries=[
                            TestCaseQueryFilterParams(test_case_id=case_id)
                            for case_id in page_ids
                        ],
                        user_id=request.user_id,
                        limit=len(page_ids),
                    )
                )
                responses_by_id.update(
                    {test_case.id: test_case for test_case in page}
                )
            responses = []
            for case_id in case_ids:
                response = responses_by_id.get(case_id)
                if response is None:
                    raise ValueError(
                        "A created test case does not exist or is not visible."
                    )
                responses.append(response)

            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return responses

    def query(
        self,
        request: TestCaseQueryServiceRequest,
    ) -> list[TestCaseQueryResponse]:
        queries = request.queries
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
        for filter_request in queries:
            conditions = []
            for field, column in filters.items():
                value = getattr(filter_request, field)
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
                        request.user_id,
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
            .offset(request.offset)
            .limit(request.limit)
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
                TestCaseVersionResponse(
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
            )

        responses = []
        for (
            test_case,
            category,
            suite,
            project,
            tip,
            status_set,
        ) in tip_rows:
            response_versions = versions_by_case[test_case.id]
            versions_by_parent: dict[
                int | None,
                list[TestCaseVersionResponse],
            ] = {}
            for version in response_versions:
                versions_by_parent.setdefault(
                    version.parent_version_id,
                    [],
                ).append(version)
            roots = versions_by_parent.get(None, [])
            if len(roots) != 1 or any(
                len(children) > 1 for children in versions_by_parent.values()
            ):
                raise ValueError("Test case version history is not linear.")
            ordered_versions: list[TestCaseVersionResponse] = []
            current_version: TestCaseVersionResponse | None = roots[0]
            while current_version is not None:
                ordered_versions.append(current_version)
                children = versions_by_parent.get(current_version.id, [])
                current_version = children[0] if children else None
            if len(ordered_versions) != len(response_versions):
                raise ValueError("Test case version history is not a single chain.")
            tip_response = TestCaseVersionResponse(
                id=tip.id,
                test_case_id=tip.test_case_id,
                created_by=tip.created_by,
                status_set_id=tip.status_set_id,
                environment_shape_id=tip.environment_shape_id,
                environment_shape=(
                    tip.environment_shape.environment_shape
                    if tip.environment_shape is not None
                    else None
                ),
                release_ready=tip.release_ready,
                parent_version_id=tip.parent_version_id,
                copied_from_version_id=tip.copied_from_version_id,
                name=tip.name,
                description=tip.description,
                steps=tip.steps,
                expected_result=tip.expected_result,
                created_at=tip.created_at,
            )
            responses.append(TestCaseQueryResponse(
                id=test_case.id,
                test_suite_id=suite.id,
                test_suite_name=suite.name,
                project_id=suite.project_id,
                project_name=project.name if project is not None else None,
                category_id=category.id,
                category_name=category.name,
                status_set_id=status_set.id,
                status_set_name=status_set.name,
                tip_version=tip_response,
                versions=ordered_versions,
            ))
        return responses

    def edit_version(
        self,
        request: TestCaseVersionUpdateServiceRequest,
    ) -> TestCaseVersionResponse:
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(TestCases.id)
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == request.test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        child = aliased(TestCaseVersions)
        parent = (
            self.db.query(TestCaseVersions)
            .filter(
                TestCaseVersions.test_case_id == test_case.id,
                ~exists().where(
                    and_(
                        child.test_case_id == TestCaseVersions.test_case_id,
                        child.parent_version_id == TestCaseVersions.id,
                    )
                ),
            )
            .one_or_none()
        )
        if parent is None or parent.id != request.parent_version_id:
            raise ValueError("Only the current test case version can be edited.")

        status_set_id = request.status_set_id
        if "status_set_id" not in request.model_fields_set:
            status_set_id = parent.status_set_id
        elif status_set_id is None:
            raise ValueError("status_set_id cannot be null.")
        environment_shape_id = (
            request.environment_shape_id
            if "environment_shape_id" in request.model_fields_set
            else parent.environment_shape_id
        )
        if self.db.get(StatusSets, status_set_id) is None:
            raise ValueError(f"Status set does not exist: {status_set_id}")
        if (
            environment_shape_id is not None
            and self.db.get(EnvironmentShapes, environment_shape_id) is None
        ):
            raise ValueError(
                f"Environment shape does not exist: {environment_shape_id}"
            )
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
            has_executions = (
                self.db.query(Executions.id)
                .join(
                    TestCaseVersions,
                    TestCaseVersions.id == Executions.test_case_version_id,
                )
                .filter(TestCaseVersions.test_case_id == test_case.id)
                .first()
                is not None
            )
            if has_executions:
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
            child = aliased(TestCaseVersions)
            current_tip = (
                self.db.query(TestCaseVersions)
                .filter(
                    TestCaseVersions.test_case_id == test_case.id,
                    ~exists().where(
                        and_(
                            child.test_case_id == TestCaseVersions.test_case_id,
                            child.parent_version_id == TestCaseVersions.id,
                        )
                    ),
                )
                .one_or_none()
            )
            if current_tip is None or current_tip.id != parent.id:
                raise ValueError(
                    "Only the current test case version can be edited."
                ) from exc
            raise
        except Exception:
            self.db.rollback()
            raise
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

    def update_category(
        self,
        request: TestCaseCategoryUpdateServiceRequest,
    ) -> TestCaseQueryResponse:
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(TestCases.id)
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == request.test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        has_executions = (
            self.db.query(Executions.id)
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .filter(TestCaseVersions.test_case_id == test_case.id)
            .first()
            is not None
        )
        if has_executions:
            raise ValueError(
                "A test case with executions cannot change category; fork it instead."
            )
        visible_category_ids = visible_categories_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(Categories.id)
        destination = (
            self.db.query(Categories)
            .filter(
                Categories.id == request.category_id,
                Categories.id.in_(visible_category_ids),
            )
            .with_for_update()
            .first()
        )
        if destination is None:
            raise ValueError("Category does not exist or is not visible.")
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
        response = self.query(
            TestCaseQueryServiceRequest(
                queries=[TestCaseQueryFilterParams(test_case_id=test_case.id)],
                user_id=request.user_id,
                limit=1,
            ),
        )
        if not response:
            raise ValueError("Test case does not exist or is not visible.")
        return response[0]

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
        visible_category_ids = visible_categories_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(Categories.id)
        destination = (
            self.db.query(Categories)
            .filter(
                Categories.id == request.category_id,
                Categories.id.in_(visible_category_ids),
            )
            .with_for_update()
            .first()
        )
        if destination is None:
            raise ValueError("Category does not exist or is not visible.")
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
        response = self.query(
            TestCaseQueryServiceRequest(
                queries=[TestCaseQueryFilterParams(test_case_id=test_case.id)],
                user_id=request.user_id,
                limit=1,
            ),
        )
        if not response:
            raise ValueError("Test case does not exist or is not visible.")
        return response[0]

    def rollback(
        self,
        request: TestCaseRollbackServiceRequest,
    ) -> TestCaseVersionResponse:
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(TestCases.id)
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == request.test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        versions = (
            self.db.query(TestCaseVersions)
            .options(joinedload(TestCaseVersions.environment_shape))
            .filter(TestCaseVersions.test_case_id == request.test_case_id)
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
        history: list[TestCaseVersions] = []
        current: TestCaseVersions | None = roots[0]
        while current is not None:
            history.append(current)
            children = children_by_parent.get(current.id, [])
            current = children[0] if children else None
        if len(history) != len(versions):
            raise ValueError("Test case version history is not a single chain.")
        version_ids = [version.id for version in history]
        if request.version_id not in version_ids:
            raise ValueError("Version does not belong to this test case.")
        target_index = version_ids.index(request.version_id)
        if target_index == len(history) - 1:
            raise ValueError("The requested version is already the current tip.")

        tip = history[-1]
        descendants = history[target_index + 1 :]
        descendant_ids = [version.id for version in descendants]
        has_executions = bool(
            descendant_ids
            and self.db.query(Executions.id)
            .filter(Executions.test_case_version_id.in_(descendant_ids))
            .first()
        )
        has_forks = (
            self.db.query(TestCaseVersions.id)
            .filter(
                TestCaseVersions.copied_from_version_id.in_(descendant_ids)
            )
            .first()
            is not None
            if descendant_ids
            else False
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
        return TestCaseVersionResponse(
            id=response_version.id,
            test_case_id=response_version.test_case_id,
            created_by=response_version.created_by,
            status_set_id=response_version.status_set_id,
            environment_shape_id=response_version.environment_shape_id,
            environment_shape=(
                response_version.environment_shape.environment_shape
                if response_version.environment_shape is not None
                else None
            ),
            release_ready=response_version.release_ready,
            parent_version_id=response_version.parent_version_id,
            copied_from_version_id=response_version.copied_from_version_id,
            name=response_version.name,
            description=response_version.description,
            steps=response_version.steps,
            expected_result=response_version.expected_result,
            created_at=response_version.created_at,
        )

    def delete_version(
        self,
        request: TestCaseVersionDeleteServiceRequest,
    ) -> TestCaseVersionDeleteResponse:
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(TestCases.id)
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == request.test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        child = aliased(TestCaseVersions)
        tip = (
            self.db.query(TestCaseVersions)
            .filter(
                TestCaseVersions.test_case_id == test_case.id,
                ~exists().where(
                    and_(
                        child.test_case_id == TestCaseVersions.test_case_id,
                        child.parent_version_id == TestCaseVersions.id,
                    )
                ),
            )
            .one_or_none()
        )
        if tip is None or tip.id != request.version_id:
            raise ValueError("Only the current test case version can be deleted.")
        if tip.parent_version_id is None:
            raise ValueError("A test case must retain at least one version.")
        if (
            self.db.query(Executions.id)
            .filter(
                Executions.test_case_version_id == request.version_id
            )
            .first()
            is not None
        ):
            raise ValueError(
                "A test case version used by an execution cannot be deleted."
            )
        if (
            self.db.query(TestCaseVersions.id)
            .filter(
                TestCaseVersions.copied_from_version_id == request.version_id
            )
            .first()
            is not None
        ):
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
        visible_ids = visible_test_cases_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        ).with_entities(TestCases.id)
        test_case = (
            self.db.query(TestCases)
            .filter(
                TestCases.id == request.test_case_id,
                TestCases.id.in_(visible_ids),
            )
            .with_for_update()
            .first()
        )
        if test_case is None:
            raise ValueError("Test case does not exist or is not visible.")
        require_case_write(
            self.db,
            test_case,
            request.user_id,
            self.project_permission_queries,
        )
        if (
            self.db.query(Executions.id)
            .join(
                TestCaseVersions,
                TestCaseVersions.id == Executions.test_case_version_id,
            )
            .filter(TestCaseVersions.test_case_id == test_case.id)
            .first()
            is not None
        ):
            raise ValueError("A test case with executions cannot be deleted.")
        versions = (
            self.db.query(TestCaseVersions)
            .options(joinedload(TestCaseVersions.environment_shape))
            .filter(TestCaseVersions.test_case_id == test_case.id)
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
        history: list[TestCaseVersions] = []
        current: TestCaseVersions | None = roots[0]
        while current is not None:
            history.append(current)
            children = children_by_parent.get(current.id, [])
            current = children[0] if children else None
        if len(history) != len(versions):
            raise ValueError("Test case version history is not a single chain.")
        history_ids = [version.id for version in history]
        if (
            history_ids
            and self.db.query(TestCaseVersions.id)
            .filter(
                TestCaseVersions.copied_from_version_id.in_(history_ids)
            )
            .first()
            is not None
        ):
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
