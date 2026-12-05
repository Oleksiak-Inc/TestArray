from sqlalchemy import and_, exists, or_, true
from sqlalchemy.orm import Session, aliased, joinedload

from app.backend.library.permissions_library import ProjectPermission
from app.backend.schemas.test_catalog.categories import CategoryResponse
from app.backend.schemas.test_catalog.test_case_versions import (
    TestCaseVersionResponse,
)
from app.backend.schemas.test_catalog.test_cases import (
    TestCaseQueryResponse,
)
from app.backend.schemas.test_catalog.test_suites import (
    TestSuiteCreateServiceRequest,
    TestSuiteDeleteServiceRequest,
    TestSuiteQueryServiceRequest,
    TestSuiteResponse,
    TestSuiteSummaryResponse,
)
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.backend.services.test_catalog.visibility_queries import (
    get_visible_suite,
    require_suite_write,
    visible_test_suites_query,
)
from app.database.model.projects.projects import Projects
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.status_sets import StatusSets
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites


class TestSuiteService:
    def __init__(self, db: Session):
        self.db = db
        self.project_permission_queries = ProjectPermissionQueries(db)

    def query(
        self,
        request: TestSuiteQueryServiceRequest,
    ) -> list[TestSuiteResponse]:
        queries = request.queries
        if not queries:
            return []

        suite_query = visible_test_suites_query(
            self.db,
            self.project_permission_queries,
            request.user_id,
        )
        alternatives = []
        for filter_request in queries:
            conditions = []
            if filter_request.test_suite_id is not None:
                conditions.append(TestSuites.id.in_(filter_request.test_suite_id))
            if filter_request.test_suite_name is not None:
                conditions.append(TestSuites.name.in_(filter_request.test_suite_name))
            if filter_request.project_id is not None:
                conditions.append(TestSuites.project_id.in_(filter_request.project_id))
            if filter_request.project_name is not None:
                project_ids = (
                    self.db.query(Projects.id)
                    .filter(Projects.name.in_(filter_request.project_name))
                )
                conditions.append(TestSuites.project_id.in_(project_ids))
            if filter_request.category_id is not None:
                conditions.append(
                    exists().where(
                        and_(
                            Categories.test_suite_id == TestSuites.id,
                            Categories.id.in_(filter_request.category_id),
                        )
                    )
                )
            if filter_request.category_name is not None:
                conditions.append(
                    exists().where(
                        and_(
                            Categories.test_suite_id == TestSuites.id,
                            Categories.name.in_(filter_request.category_name),
                        )
                    )
                )
            alternatives.append(and_(*conditions) if conditions else true())
        suite_rows = (
            suite_query.filter(or_(*alternatives))
            .order_by(TestSuites.id)
            .offset(request.offset)
            .limit(request.limit)
            .all()
        )
        suite_ids = [suite.id for suite in suite_rows]
        if not suite_ids:
            return []

        project_names = {
            project.id: project.name
            for project in self.db.query(Projects)
            .filter(
                Projects.id.in_(
                    {
                        suite.project_id
                        for suite in suite_rows
                        if suite.project_id is not None
                    }
                )
            )
            .all()
        }
        category_rows = (
            self.db.query(Categories)
            .filter(Categories.test_suite_id.in_(suite_ids))
            .order_by(Categories.test_suite_id, Categories.id)
            .all()
        )
        categories_by_suite: dict[int, list[CategoryResponse]] = {
            suite_id: [] for suite_id in suite_ids
        }
        for category in category_rows:
            suite = next(s for s in suite_rows if s.id == category.test_suite_id)
            categories_by_suite[category.test_suite_id].append(
                CategoryResponse(
                    id=category.id,
                    test_suite_id=category.test_suite_id,
                    test_suite_name=suite.name,
                    name=category.name,
                )
            )

        child = aliased(TestCaseVersions)
        tip_rows = (
            self.db.query(
                TestCases,
                Categories,
                TestCaseVersions,
                StatusSets,
            )
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .join(
                TestCaseVersions,
                TestCaseVersions.test_case_id == TestCases.id,
            )
            .join(StatusSets, StatusSets.id == TestCaseVersions.status_set_id)
            .filter(
                TestSuites.id.in_(suite_ids),
                ~exists().where(
                    and_(
                        child.test_case_id == TestCaseVersions.test_case_id,
                        child.parent_version_id == TestCaseVersions.id,
                    )
                ),
            )
            .options(joinedload(TestCaseVersions.environment_shape))
            .order_by(TestSuites.id, Categories.id, TestCases.id)
            .all()
        )
        case_ids = [test_case.id for test_case, *_ in tip_rows]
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

        cases_by_suite: dict[int, list[TestCaseQueryResponse]] = {
            suite_id: [] for suite_id in suite_ids
        }
        for test_case, category, tip, status_set in tip_rows:
            suite = next(
                suite
                for suite in suite_rows
                if suite.id == category.test_suite_id
            )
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
            case_versions = versions_by_case[test_case.id]
            versions_by_parent: dict[
                int | None,
                list[TestCaseVersionResponse],
            ] = {}
            for version in case_versions:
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
            if len(ordered_versions) != len(case_versions):
                raise ValueError("Test case version history is not a single chain.")
            cases_by_suite[category.test_suite_id].append(
                TestCaseQueryResponse(
                    id=test_case.id,
                    test_suite_id=suite.id,
                    test_suite_name=suite.name,
                    project_id=suite.project_id,
                    project_name=project_names.get(suite.project_id),
                    category_id=category.id,
                    category_name=category.name,
                    status_set_id=status_set.id,
                    status_set_name=status_set.name,
                    tip_version=tip_response,
                    versions=ordered_versions,
                )
            )

        return [
            TestSuiteResponse(
                id=suite.id,
                name=suite.name,
                project_id=suite.project_id,
                creator_id=suite.creator_id,
                created_at=suite.created_at,
                categories=categories_by_suite[suite.id],
                test_cases=cases_by_suite[suite.id],
            )
            for suite in suite_rows
        ]

    def create(
        self,
        request: TestSuiteCreateServiceRequest,
    ) -> TestSuiteSummaryResponse:
        name = request.name.strip()
        if not name:
            raise ValueError("Test suite name cannot be empty.")
        if request.project_id is not None:
            exists_project = (
                self.db.query(Projects.id)
                .filter(Projects.id == request.project_id)
                .first()
            )
            if exists_project is None:
                raise ValueError(f"Project does not exist: {request.project_id}")
            self.project_permission_queries.require_projects(
                {request.project_id},
                request.user_id,
                ProjectPermission.TEST_CATALOG_WRITE_SCOPED,
            )
        suite = TestSuites(
            name=name,
            project_id=request.project_id,
            active=True,
            creator_id=request.user_id,
        )
        try:
            self.db.add(suite)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return TestSuiteSummaryResponse(
            id=suite.id,
            name=suite.name,
            project_id=suite.project_id,
            creator_id=suite.creator_id,
            created_at=suite.created_at,
        )

    def delete(
        self,
        request: TestSuiteDeleteServiceRequest,
    ) -> TestSuiteSummaryResponse:
        suite = get_visible_suite(
            self.db,
            self.project_permission_queries,
            request.test_suite_id,
            request.user_id,
        )
        require_suite_write(suite, request.user_id, self.project_permission_queries)
        suite.active = False
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return TestSuiteSummaryResponse(
            id=suite.id,
            name=suite.name,
            project_id=suite.project_id,
            creator_id=suite.creator_id,
            created_at=suite.created_at,
        )
