import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.backend.library.permissions_library import ProjectPermission
from app.backend.services.test_execution.analytics import ExecutionAnalyticsService
from app.backend.services.utils.project_permissions import ProjectPermissionDenied
from app.database.base import Base
from app.database.model import *  # noqa: F403


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@unittest.skipUnless(
    TEST_DATABASE_URL,
    "Set TEST_DATABASE_URL to run PostgreSQL analytics regression tests.",
)
class ExecutionAnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = f"analytics_test_{uuid.uuid4().hex}"
        cls.admin_engine = create_engine(TEST_DATABASE_URL)
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{cls.schema}"'))

        cls.engine = create_engine(
            TEST_DATABASE_URL,
            connect_args={"options": f"-csearch_path={cls.schema}"},
        )
        Base.metadata.create_all(cls.engine)
        cls.session_factory = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{cls.schema}" CASCADE'))
        cls.admin_engine.dispose()

    def setUp(self):
        self.db: Session = self.session_factory()
        self.project_id = 1
        self.user_id = 1
        self.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
        self._create_data()
        self.service = ExecutionAnalyticsService(self.db)

    def tearDown(self):
        self.db.rollback()
        self.db.close()

    def test_run_analytics_preserve_counts_filters_timing_and_user_breakdowns(self):
        categories = self.service.run_categories(1, self.user_id)[0]
        self.assertEqual(
            [(item.category_id, item.all_execution_count, item.done_execution_count)
             for item in categories.categories],
            [(1, 4, 1), (2, 1, 1)],
        )
        self.assertEqual(
            [
                (status.status_id, status.execution_count)
                for status in categories.categories[0].status_sets[0].statuses
            ],
            [(1, 3), (None, 1)],
        )
        self.assertEqual(categories.timing_coverage.execution_count, 5)
        self.assertEqual(categories.timing_coverage.usable_execution_count, 4)
        self.assertEqual(categories.timing_coverage.coverage_state, "partial")
        self.assertTrue(categories.timing_provisional)
        self.assertGreaterEqual(categories.total_effort_seconds, 75 * 60)
        self.assertLess(categories.total_effort_seconds, 75 * 60 + 10)
        self.assertGreaterEqual(categories.run_span_seconds, 60 * 60)
        self.assertLess(categories.run_span_seconds, 60 * 60 + 10)

        environments = self.service.run_environments(1, self.user_id)[0]
        self.assertEqual(
            [(item.environment, item.all_execution_count, item.done_execution_count)
             for item in environments.environments],
            [(None, 2, 0), ({"os": "linux"}, 2, 2), ({"os": "windows"}, 1, 0)],
        )
        self.assertEqual(environments.timing_coverage.usable_execution_count, 4)

        filtered = self.service.run_categories(
            1,
            self.user_id,
            completed_from=(
                self.started_at + timedelta(minutes=50)
            ).date(),
            completed_to=(
                self.started_at + timedelta(minutes=70)
            ).date(),
        )[0]
        self.assertEqual(filtered.timing_coverage.execution_count, 2)
        self.assertEqual(filtered.timing_coverage.usable_execution_count, 2)
        self.assertFalse(filtered.timing_provisional)
        self.assertAlmostEqual(filtered.total_effort_seconds, 75 * 60, delta=1)
        self.assertAlmostEqual(filtered.run_span_seconds, 60 * 60, delta=1)

        no_completions = self.service.run_categories(
            1,
            self.user_id,
            completed_from=(self.started_at + timedelta(days=1)).date(),
        )[0]
        self.assertEqual(no_completions.timing_coverage.execution_count, 0)
        self.assertEqual(no_completions.timing_coverage.coverage_state, "complete")
        self.assertEqual(no_completions.total_effort_seconds, 0)

        empty_run = self.service.run_categories(3, self.user_id)[0]
        self.assertEqual(empty_run.categories, [])
        self.assertEqual(empty_run.timing_coverage.execution_count, 0)
        self.assertEqual(empty_run.total_effort_seconds, 0)

        project_runs = self.service.project_runs_by_user(
            self.project_id,
            self.user_id,
        )
        self.assertEqual([item.run_id for item in project_runs], [1, 2, 3])
        first_run = project_runs[0]
        self.assertEqual(first_run.all_execution_count, 5)
        self.assertEqual(first_run.done_execution_count, 2)
        self.assertEqual(first_run.timing_coverage.usable_execution_count, 4)
        self.assertEqual([user.user_id for user in first_run.users], [1, 2])
        self.assertEqual(first_run.users[0].done_execution_count, 1)
        self.assertAlmostEqual(
            first_run.users[0].total_effort_seconds,
            45 * 60,
            delta=10,
        )
        self.assertEqual(project_runs[1].all_execution_count, 2)
        self.assertEqual(project_runs[1].timing_coverage.usable_execution_count, 1)
        self.assertEqual(project_runs[2].all_execution_count, 0)
        self.assertEqual(project_runs[2].total_effort_seconds, 0)
        self.assertEqual(project_runs[2].timing_coverage.coverage_state, "complete")

        with self.assertRaises(ProjectPermissionDenied):
            self.service.run_categories(1, 2)
        with self.assertRaises(ProjectPermissionDenied):
            self.service.project_runs_by_user(self.project_id, 2)

        from app.database.model.test_catalog.test_suites import TestSuites
        from app.database.model.test_execution.execution_revisions import ExecutionRevisions

        revision = (
            self.db.query(ExecutionRevisions)
            .filter(
                ExecutionRevisions.execution_id == 1,
                ExecutionRevisions.revision_number == 4,
            )
            .one()
        )
        revision.status_id = 2
        self.db.flush()
        with self.assertRaisesRegex(RuntimeError, "execution 1"):
            self.service.run_categories(1, self.user_id)
        self.db.rollback()

        revision = (
            self.db.query(ExecutionRevisions)
            .filter(
                ExecutionRevisions.execution_id == 3,
                ExecutionRevisions.revision_number == 1,
            )
            .one()
        )
        revision.environment = "not an environment object"
        self.db.flush()
        with self.assertRaisesRegex(RuntimeError, "Execution 3"):
            self.service.run_environments(1, self.user_id)
        self.db.rollback()

        suite = self.db.query(TestSuites).filter(TestSuites.id == 1).one()
        suite.active = False
        self.db.flush()
        with self.assertRaises(ProjectPermissionDenied):
            self.service.run_environments(1, self.user_id)
        self.db.rollback()

    def _create_data(self):
        from app.database.model.identity.users import Users
        from app.database.model.projects.clients import Clients
        from app.database.model.projects.project_members import ProjectMembers
        from app.database.model.projects.project_permissions import ProjectPermissions
        from app.database.model.projects.project_role_permissions import ProjectRolePermissions
        from app.database.model.projects.project_roles import ProjectRoles
        from app.database.model.projects.projects import Projects
        from app.database.model.test_catalog.categories import Categories
        from app.database.model.test_catalog.environment_shapes import EnvironmentShapes
        from app.database.model.test_catalog.status_sets import StatusSets
        from app.database.model.test_catalog.statuses import Statuses
        from app.database.model.test_catalog.test_case_versions import TestCaseVersions
        from app.database.model.test_catalog.test_cases import TestCases
        from app.database.model.test_catalog.test_suites import TestSuites
        from app.database.model.test_execution.execution_revisions import ExecutionRevisions
        from app.database.model.test_execution.executions import Executions
        from app.database.model.test_execution.runs import Runs

        users = [
            Users(
                id=user_id,
                first_name=f"User {user_id}",
                last_name="Test",
                email=f"user{user_id}@example.test",
                active=True,
            )
            for user_id in (1, 2)
        ]
        self.db.add_all(users)
        self.db.flush()

        self.db.add(Clients(id=1, name="Analytics client"))
        self.db.flush()
        self.db.add(
            Projects(
                id=self.project_id,
                name="Analytics project",
                client_id=1,
                creator_id=self.user_id,
            )
        )
        self.db.add_all(
            [
                TestSuites(id=1, name="Public suite", project_id=None, active=True),
                StatusSets(id=1, name="Status set one"),
                StatusSets(id=2, name="Status set two"),
                EnvironmentShapes(
                    id=1,
                    environment_shape={"type": "object"},
                ),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                ProjectRoles(
                    id=1,
                    name="Analytics reader",
                    rank=1,
                ),
                ProjectPermissions(
                    id=1,
                    code=ProjectPermission.TEST_EXECUTION_READ_SCOPED.code,
                    description="Read project executions",
                ),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                ProjectRolePermissions(role_id=1, permission_id=1),
                ProjectMembers(
                    project_id=self.project_id,
                    user_id=self.user_id,
                    role_id=1,
                ),
            ]
        )
        self.db.add_all(
            [
                Categories(id=1, test_suite_id=1, name="Category one"),
                Categories(id=2, test_suite_id=1, name="Category two"),
                Statuses(id=1, status_set_id=1, name="Passed"),
                Statuses(id=2, status_set_id=2, name="Failed"),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                TestCases(id=1, category_id=1),
                TestCases(id=2, category_id=2),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                TestCaseVersions(
                    id=1,
                    test_case_id=1,
                    created_by=self.user_id,
                    status_set_id=1,
                    environment_shape_id=1,
                ),
                TestCaseVersions(
                    id=2,
                    test_case_id=2,
                    created_by=self.user_id,
                    status_set_id=2,
                    environment_shape_id=1,
                ),
            ]
        )
        self.db.add_all(
            [
                Runs(
                    id=1,
                    name="Started run",
                    created_by=self.user_id,
                    project_id=self.project_id,
                    started_at=self.started_at,
                ),
                Runs(
                    id=2,
                    name="Unstarted run",
                    created_by=self.user_id,
                    project_id=self.project_id,
                ),
                Runs(
                    id=3,
                    name="Empty run",
                    created_by=self.user_id,
                    project_id=self.project_id,
                ),
            ]
        )
        self.db.flush()

        revision_data = [
            (
                1,
                1,
                "started",
                self.started_at + timedelta(minutes=10),
                True,
                self.started_at + timedelta(minutes=10),
                self.started_at + timedelta(minutes=10),
                1,
                {"os": "linux"},
            ),
            (
                1,
                2,
                "paused",
                self.started_at + timedelta(minutes=30),
                False,
                self.started_at + timedelta(minutes=10),
                None,
                1,
                {"os": "linux"},
            ),
            (
                1,
                3,
                "resumed",
                self.started_at + timedelta(minutes=45),
                True,
                self.started_at + timedelta(minutes=10),
                None,
                1,
                {"os": "linux"},
            ),
            (
                1,
                4,
                "completed",
                self.started_at + timedelta(minutes=75),
                False,
                self.started_at + timedelta(minutes=10),
                self.started_at + timedelta(minutes=70),
                1,
                {"os": "linux"},
            ),
            (
                2,
                1,
                "started",
                self.started_at + timedelta(minutes=20),
                True,
                self.started_at + timedelta(minutes=20),
                None,
                2,
                {"os": "linux"},
            ),
            (
                2,
                2,
                "completed",
                self.started_at + timedelta(minutes=50),
                False,
                self.started_at + timedelta(minutes=20),
                self.started_at + timedelta(minutes=50),
                2,
                {"os": "linux"},
            ),
            (
                3,
                1,
                "started",
                self.started_at + timedelta(minutes=120),
                True,
                self.started_at + timedelta(minutes=120),
                None,
                1,
                {"os": "windows"},
            ),
            (
                4,
                1,
                "created",
                self.started_at,
                False,
                None,
                None,
                None,
                None,
            ),
            (
                5,
                1,
                "legacy_snapshot",
                self.started_at,
                False,
                self.started_at + timedelta(minutes=5),
                None,
                1,
                None,
            ),
            (6, 1, "started", self.started_at, True, self.started_at, None, 1, None),
            (7, 1, "created", self.started_at, False, None, None, None, None),
        ]
        execution_run_version_assignee = {
            1: (1, 1, 1),
            2: (1, 2, 2),
            3: (1, 1, 1),
            4: (1, 1, None),
            5: (1, 1, None),
            6: (2, 1, 1),
            7: (2, 1, None),
        }
        self.db.add_all(
            [
                Executions(
                    id=execution_id,
                    run_id=run_id,
                    test_case_version_id=version_id,
                    created_by=self.user_id,
                )
                for execution_id, (run_id, version_id, _) in (
                    execution_run_version_assignee.items()
                )
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                ExecutionRevisions(
                    execution_id=execution_id,
                    revision_number=revision_number,
                    timeline_sequence=revision_number,
                    action=action,
                    created_at=created_at,
                    created_by=self.user_id,
                    assigned_to=execution_run_version_assignee[execution_id][2],
                    running=running,
                    started_at=started_at,
                    completed_at=completed_at,
                    status_id=status_id,
                    environment=environment,
                )
                for (
                    execution_id,
                    revision_number,
                    action,
                    created_at,
                    running,
                    started_at,
                    completed_at,
                    status_id,
                    environment,
                ) in revision_data
            ]
        )
        self.db.commit()
