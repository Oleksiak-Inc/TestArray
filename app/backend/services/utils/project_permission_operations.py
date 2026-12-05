from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import Query, aliased

from app.backend.library.permissions_library import ProjectPermission
from app.backend.services.utils.service import BaseOperations
from app.database.model.projects.project_members import ProjectMembers
from app.database.model.projects.project_permissions import ProjectPermissions
from app.database.model.projects.project_role_permissions import ProjectRolePermissions
from app.database.model.projects.project_roles import ProjectRoles
from app.database.model.projects.projects import Projects
from app.database.model.test_catalog.categories import Categories
from app.database.model.test_catalog.status_sets import StatusSets
from app.database.model.test_catalog.test_case_versions import TestCaseVersions
from app.database.model.test_catalog.test_cases import TestCases
from app.database.model.test_catalog.test_suites import TestSuites


class ProjectPermissionDenied(ValueError):
    """Raised when a user lacks a project-scoped permission."""


class ProjectPermissionOperations(BaseOperations):
    def get_project_permission_query(
        self,
        user_id: int,
        permission: ProjectPermission,
    ) -> Query[int]:
        return (
            self.db.query(ProjectMembers.project_id)
            .join(ProjectRoles, ProjectRoles.id == ProjectMembers.role_id)
            .join(
                ProjectRolePermissions,
                ProjectRolePermissions.role_id == ProjectRoles.id,
            )
            .join(
                ProjectPermissions,
                ProjectPermissions.id == ProjectRolePermissions.permission_id,
            )
            .filter(
                ProjectMembers.user_id == user_id,
                ProjectPermissions.code == permission.code,
            )
        )

    def require_project_permission(
        self,
        project_ids: set[int],
        user_id: int,
        permission: ProjectPermission,
    ) -> None:
        if not project_ids:
            return
        allowed_project_ids = {
            project_id
            for (project_id,) in self.get_project_permission_query(
                user_id=user_id,
                permission=permission,
            )
            .filter(ProjectMembers.project_id.in_(project_ids))
            .distinct()
            .all()
        }
        unauthorized_project_ids = project_ids - allowed_project_ids
        if unauthorized_project_ids:
            raise ProjectPermissionDenied(
                "User does not have the required project permission for "
                f"projects: {sorted(unauthorized_project_ids)}"
            )

    def get_visible_suite(self, suite_id: int, user_id: int) -> TestSuites:
        suite = (
            self.visible_test_suites_query(user_id)
            .filter(TestSuites.id == suite_id)
            .with_for_update()
            .first()
        )
        if suite is None:
            raise ValueError("Test suite does not exist or is not visible.")
        return suite

    def require_suite_write(self, suite: TestSuites, user_id: int) -> None:
        if suite.project_id is not None:
            self.require_project_permission(
                {suite.project_id},
                user_id,
                ProjectPermission.TEST_CATALOG_WRITE_SCOPED,
            )

    def require_case_write(self, test_case: TestCases, user_id: int) -> None:
        suite = (
            self.db.query(TestSuites)
            .join(Categories, Categories.test_suite_id == TestSuites.id)
            .filter(Categories.id == test_case.category_id)
            .one()
        )
        self.require_suite_write(suite, user_id)

    def visible_test_suite_filter(self, user_id: int):
        readable_project_ids = self.get_project_permission_query(
            user_id=user_id,
            permission=ProjectPermission.TEST_CATALOG_READ_SCOPED,
        )
        return or_(
            TestSuites.project_id.is_(None),
            TestSuites.project_id.in_(readable_project_ids),
        )

    def visible_test_case_tip_filter(self):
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
                )
            )
        )

    def visible_test_suites_query(self, user_id: int) -> Query[TestSuites]:
        return (
            self.db.query(TestSuites)
            .filter(
                TestSuites.active.is_(True),
                self.visible_test_suite_filter(user_id),
            )
        )

    def visible_categories_query(self, user_id: int) -> Query[Categories]:
        return (
            self.db.query(Categories)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .filter(
                TestSuites.active.is_(True),
                self.visible_test_suite_filter(user_id),
            )
            .distinct()
        )

    def visible_test_cases_query(self, user_id: int) -> Query[TestCases]:
        return (
            self.db.query(TestCases)
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .filter(
                TestSuites.active.is_(True),
                self.visible_test_suite_filter(user_id),
                self.visible_test_case_tip_filter(),
            )
            .distinct()
        )

    def visible_test_case_versions_query(
        self,
        user_id: int,
    ) -> Query[TestCaseVersions]:
        return (
            self.db.query(TestCaseVersions)
            .join(TestCases, TestCases.id == TestCaseVersions.test_case_id)
            .join(Categories, Categories.id == TestCases.category_id)
            .join(TestSuites, TestSuites.id == Categories.test_suite_id)
            .filter(
                TestSuites.active.is_(True),
                self.visible_test_suite_filter(user_id),
            )
            .distinct()
        )

    def visible_test_suite_tip_query(
        self,
        user_id: int,
    ) -> Query:
        child = aliased(TestCaseVersions)
        return (
            self.db.query(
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
                self.visible_test_suite_filter(user_id),
            )
            .join(
                TestCaseVersions,
                TestCaseVersions.test_case_id == TestCases.id,
            )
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
