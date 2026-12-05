from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import Query, Session, aliased

from app.backend.library.permissions_library import ProjectPermission
from app.backend.services.utils.project_permissions import ProjectPermissionQueries
from app.database.model.projects.projects import Projects
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.status_sets import StatusSets
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites


def visible_test_suite_filter(
    project_permissions: ProjectPermissionQueries,
    user_id: int,
):
    readable_project_ids = project_permissions.projects_with_permission(
        user_id=user_id,
        permission=ProjectPermission.TEST_CATALOG_READ_SCOPED,
    )
    return or_(
        TestSuites.project_id.is_(None),
        TestSuites.project_id.in_(readable_project_ids),
    )


def visible_test_case_tip_filter():
    tip = aliased(TestCaseVersions)
    child = aliased(TestCaseVersions)
    return exists().where(
        and_(
            tip.test_case_id == TestCases.id,
            ~exists().where(
                and_(
                    child.test_case_id == tip.test_case_id,
                    child.parent_version_id == tip.id,
                )
            ),
        )
    )


def visible_test_suites_query(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    user_id: int,
) -> Query[TestSuites]:
    return db.query(TestSuites).filter(
        TestSuites.active.is_(True),
        visible_test_suite_filter(project_permissions, user_id),
    )


def visible_categories_query(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    user_id: int,
) -> Query[Categories]:
    return (
        db.query(Categories)
        .join(TestSuites, TestSuites.id == Categories.test_suite_id)
        .filter(
            TestSuites.active.is_(True),
            visible_test_suite_filter(project_permissions, user_id),
        )
        .distinct()
    )


def visible_test_cases_query(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    user_id: int,
) -> Query[TestCases]:
    return (
        db.query(TestCases)
        .join(Categories, Categories.id == TestCases.category_id)
        .join(TestSuites, TestSuites.id == Categories.test_suite_id)
        .filter(
            TestSuites.active.is_(True),
            visible_test_suite_filter(project_permissions, user_id),
            visible_test_case_tip_filter(),
        )
        .distinct()
    )


def visible_test_case_versions_query(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    user_id: int,
) -> Query[TestCaseVersions]:
    return (
        db.query(TestCaseVersions)
        .join(TestCases, TestCases.id == TestCaseVersions.test_case_id)
        .join(Categories, Categories.id == TestCases.category_id)
        .join(TestSuites, TestSuites.id == Categories.test_suite_id)
        .filter(
            TestSuites.active.is_(True),
            visible_test_suite_filter(project_permissions, user_id),
        )
        .distinct()
    )


def visible_test_suite_tip_query(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    user_id: int,
) -> Query:
    child = aliased(TestCaseVersions)
    return (
        db.query(
            TestSuites,
            TestCases,
            TestCaseVersions,
            Categories,
            Projects,
            StatusSets,
        )
        .join(Categories, Categories.test_suite_id == TestSuites.id)
        .join(TestCases, TestCases.category_id == Categories.id)
        .outerjoin(Projects, Projects.id == TestSuites.project_id)
        .filter(
            TestSuites.active.is_(True),
            visible_test_suite_filter(project_permissions, user_id),
        )
        .join(TestCaseVersions, TestCaseVersions.test_case_id == TestCases.id)
        .filter(
            ~exists().where(
                and_(
                    child.test_case_id == TestCaseVersions.test_case_id,
                    child.parent_version_id == TestCaseVersions.id,
                )
            )
        )
        .join(StatusSets, StatusSets.id == TestCaseVersions.status_set_id)
        .distinct()
    )


def get_visible_suite(
    db: Session,
    project_permissions: ProjectPermissionQueries,
    suite_id: int,
    user_id: int,
) -> TestSuites:
    suite = (
        db.query(TestSuites)
        .filter(
            TestSuites.id == suite_id,
            TestSuites.active.is_(True),
            visible_test_suite_filter(project_permissions, user_id),
        )
        .with_for_update()
        .first()
    )
    if suite is None:
        raise ValueError("Test suite does not exist or is not visible.")
    return suite


def require_suite_write(
    suite: TestSuites,
    user_id: int,
    project_permissions: ProjectPermissionQueries,
) -> None:
    if suite.project_id is not None:
        project_permissions.require_projects(
            {suite.project_id},
            user_id,
            ProjectPermission.TEST_CATALOG_WRITE_SCOPED,
        )


def require_case_write(
    db: Session,
    test_case: TestCases,
    user_id: int,
    project_permissions: ProjectPermissionQueries,
) -> None:
    suite = (
        db.query(TestSuites)
        .join(Categories, Categories.test_suite_id == TestSuites.id)
        .filter(Categories.id == test_case.category_id)
        .one()
    )
    require_suite_write(suite, user_id, project_permissions)
