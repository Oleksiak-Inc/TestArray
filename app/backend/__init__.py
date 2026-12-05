
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
import httpx
from starlette.middleware.cors import CORSMiddleware

from app.backend.request_logging import RequestLoggingMiddleware
from app.utils.config import settings
from app.backend.api import router as api_router
from app.backend.bootstrap.environment_shapes import seed_environment_shapes
from app.backend.bootstrap.execution_relationship_types import (
    seed_execution_relationship_types,
)
from app.backend.bootstrap.platform_groups import seed_platform_groups
from app.backend.bootstrap.permissions import seed_permission_catalogs
from app.backend.bootstrap.project_roles import seed_project_roles
from app.backend.bootstrap.platform_users import seed_platform_users

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    logger.addHandler(handler)
logger.propagate = False


def create_app() -> FastAPI:
    logger_token = settings.REQUEST_LOGGER_TOKEN
    if not logger_token:
        raise RuntimeError("REQUEST_LOGGER_TOKEN must be configured")

    frontend_origins = [origin.strip() for origin in settings.FRONTEND_ORIGINS.split(",") if origin.strip()]

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Bootstrapping permission catalogs")
        permission_summaries = seed_permission_catalogs()
        for scope, summary in permission_summaries.items():
            logger.info(
                "Bootstrapped %s permissions: created=%d, updated=%d, unchanged=%d",
                scope,
                summary.created,
                summary.updated,
                summary.unchanged,
            )
            if summary.obsolete:
                logger.warning(
                    "%d obsolete %s permissions remain in the database",
                    summary.obsolete,
                    scope,
                )

        environment_shape_summary = seed_environment_shapes()
        logger.info(
            "Bootstrapped environment shapes: created=%d",
            environment_shape_summary.shapes_created,
        )

        role_summary = seed_project_roles()
        logger.info(
            "Bootstrapped project roles: created=%d, updated=%d, "
            "permission assignments created=%d, removed=%d",
            role_summary.roles_created,
            role_summary.roles_updated,
            role_summary.assignments_created,
            role_summary.assignments_removed,
        )

        relationship_type_summary = seed_execution_relationship_types()
        logger.info(
            "Bootstrapped execution relationship types: created=%d",
            relationship_type_summary.types_created,
        )

        platform_group_summary = seed_platform_groups()
        logger.info(
            "Bootstrapped platform groups: created=%d, "
            "permission assignments created=%d, removed=%d",
            platform_group_summary.groups_created,
            platform_group_summary.assignments_created,
            platform_group_summary.assignments_removed,
        )

        platform_user_summary = seed_platform_users()
        logger.info(
            "Bootstrapped platform users: created=%d, group memberships created=%d",
            platform_user_summary.users_created,
            platform_user_summary.memberships_created,
        )
        async with httpx.AsyncClient() as request_logger_client:
            app.state.request_logger_client = request_logger_client
            yield

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        docs_url=f"{settings.API_V1_STR}/docs",
        redoc_url=f"{settings.API_V1_STR}/redoc",
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=frontend_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(
        RequestLoggingMiddleware,
        api_prefix=settings.API_V1_STR,
        logger_url=settings.REQUEST_LOGGER_URL,
        logger_token=logger_token,
        timeout_seconds=settings.REQUEST_LOGGER_TIMEOUT_SECONDS,
        retries=settings.REQUEST_LOGGER_RETRIES,
    )

    app.include_router(api_router, prefix=settings.API_V1_STR)

    return app