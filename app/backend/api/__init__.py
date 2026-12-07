from fastapi import APIRouter

from .admin import admin_ops
from .v1.security import (
    session,
)
from .v1.identity import (
    authentication,
    user,
    user_groups,
    user_group_members,
)
from .v1.projects import (
    clients,
    project_members,
    projects,
)
from .v1.test_catalog import (
    categories,
    environment_shapes,
    statuses,
    test_cases,
    test_suites,
)
from .v1.test_execution import analytics, runs


router = APIRouter()
router.include_router(authentication.router)
router.include_router(user.router)
router.include_router(user_groups.router)
router.include_router(user_group_members.router)

router.include_router(session.router)

router.include_router(clients.router)
router.include_router(projects.router)
router.include_router(project_members.router)
router.include_router(categories.router)
router.include_router(environment_shapes.router)
router.include_router(statuses.router)
router.include_router(test_cases.router)
router.include_router(test_suites.router)
router.include_router(runs.router)
router.include_router(analytics.router)

router.include_router(admin_ops.router)