# TestArray

TestArray is a test-tracking application under development, with a web
frontend, a FastAPI backend, a request logger, and PostgreSQL. It supports
platform/user administration, projects, a versioned test catalog, and test
execution.

## Documentation

- [Application architecture and domain model](docs/architecture.md) describes the
  application layers, API conventions, data model, and links to the current
  identity, security, project, catalog, and execution contracts.
- [Backend API reference](docs/backend_api_reference.md) indexes the API
  routes; the running FastAPI OpenAPI page remains authoritative for schemas.
- [Backend operations and configuration](docs/backend_operations.md) covers
  Compose settings, startup, health, and backup boundaries.
- [Database and migrations](docs/database_migrations.md) records the current
  migration chain and schema-authority cautions.
- [Test execution architecture](docs/architecture_test_execution.md) documents
  implemented runs and executions, revision history, attachment timeline,
  completion workflow, permissions, and API contract.
- [Execution assignee handoff refactor](docs/refactor_execution_assignee_handoff.md)
  describes the proposed paused-execution reassignment flow.
- [Platform administration design](docs/platform_administration_design.md)
  describes user administration, platform group assignment, and
  first-human-admin bootstrap. It also records implementation decisions.
- [Frontend flow design](docs/frontend/frontend_flow.md) describes current
  frontend capabilities and UX guidance; consult its implementation-status
  note to distinguish current behavior from design intent.
- [Documentation currency review](docs/documentation_currency_review.md)
  summarizes each Markdown document's currency and usefulness.
- [Historical refactor and design archive](docs/historical_refactor_designs.md)
  preserves completed and superseded plans; the execution and catalog
  architecture documents are the current behavior references.
- [API request logging design](docs/request_logging_design.md) describes the
  implemented request telemetry and identifies remaining operational work.
- When running, FastAPI serves interactive API documentation at
  `/<API_V1_STR>/docs` and OpenAPI JSON at `/<API_V1_STR>/openapi.json`.
  `API_V1_STR` is set in the application environment.

## Run the application locally

The complete development stack runs in Docker Compose: PostgreSQL, one-shot
Alembic migration, backend API, request logger, and frontend. Docker Compose
provides local-only development defaults; override credentials before using
the stack beyond a local development machine.

### Prepare the Compose environment

Before starting the stack, create the root Compose environment file from the
template:

```sh
cp .env.example .env
```

Edit `.env` and replace the placeholder values for `POSTGRES_PASSWORD`,
`REQUEST_LOGGER_TOKEN`, and `SUPERUSER_PASSWORD` with distinct values. For
example, generate a random value with `openssl rand -hex 32`. The logger token
is passed to the backend and logger automatically. Compose reads this root
`.env` file to substitute variables in `compose.yaml`; the other container
settings are defined there, so `.env.example` is not meant to list every
application setting. It is separate from the backend's `.env.development`
file used for running the backend directly. Do not copy
`.env.development.example` for this Compose workflow. Keep `.env` private and
do not commit it.

The template also sets the published backend port and upload directory. Change
`BACKEND_PORT` if port 8002 is already in use, and set `UPLOADS_HOST_DIR` if
you want attachment files stored outside the default `./uploads` directory.
The first-human-admin bootstrap token is optional; configure it when you are
ready to perform that one-time setup.

For a first human platform administrator, generate a one-time
`FIRST_ADMIN_BOOTSTRAP_TOKEN` (at least 32 characters) and provide it through
the deployment secret store or root `.env` file. After migrations and startup
seeding have completed, run
`docker compose exec backend python -m app.backend.bootstrap.first_admin`.
The command prompts for the token and account details without placing the
password or token in command arguments. Remove the token from the environment
and restart the backend after successful bootstrap. A database marker prevents
the CLI from completing a second time.

After preparing `.env`, start the application from the project root:

```sh
docker compose up --build
```

Open the frontend at <http://localhost:3000> and the backend API docs at
<http://localhost:8002/api/v1/docs>. The backend is published on host port
8002 by default to avoid conflicts with an existing local API on port 8000;
override `BACKEND_PORT` if needed. The frontend proxies API calls to the
backend, while the backend sends each request event to the internal logger
service. PostgreSQL and the logger are not published to the host. Database data
is preserved in a named volume. Uploaded attachments are stored on the host,
outside the containers: set `UPLOADS_HOST_DIR` in the root `.env` file to the
desired host directory, for example:

```dotenv
UPLOADS_HOST_DIR=/path/to/your/attachment-storage
UPLOADS_UID=1000
UPLOADS_GID=1000
```

It defaults to `./uploads` relative to the Compose project directory and is
mounted into the backend at `/data/uploads`. `UPLOADS_UID` and `UPLOADS_GID`
set the backend process identity so it can write to the mounted directory;
their defaults match the common WSL/Linux user ID `1000`. If the directory is
owned by another user, set these to the directory owner's numeric IDs (check
with `id -u` and `id -g`).

To stop the stack, press Ctrl+C. To stop it in the background, use
`docker compose down`; this keeps database and upload data.
`docker compose down --volumes` removes the database volume, but does not
remove host-stored uploads.

Backend configuration is defined in [config.py](app/utils/config.py). For
manual non-container development, copy
[.env.development.example](.env.development.example) to `.env.development`,
replace its placeholder credentials, and run the [backend](app/run.py) and
[logger](app/logger_service.py) as separate processes. This file configures
those processes; it is not the Compose root `.env` file.

The application lifespan seeds permission catalogs, project roles, platform
groups, and configured platform users. Database migrations are managed with
Alembic; migration configuration is in [alembic.ini](alembic.ini).
Platform user activation and group changes are auditable; the administration
workflow is described in
[Platform administration design](docs/platform_administration_design.md).

To add the sample users, projects, catalog, and execution records to a local
development database after applying migrations, run:

```sh
ENVIRONMENT=development python -m app.backend.bootstrap.demo_data
```

The seed is additive and idempotent. It does not remove existing records. It
prints randomly generated passwords only when it creates the demo accounts;
save those credentials from the first run if you need to sign in later.

## Implemented application scope

The API and frontend currently support identity and platform administration,
client/project creation and management, project membership and roles,
versioned test-catalog management, run setup, and test execution. Execution
workflows include assignment, start, updates, invalidation/replacement,
completion, attachment upload/download, and revision history. Platform and
project-scoped permissions are enforced by the backend.

The frontend includes the main workflows for these areas, but not every
administrative or analytics capability is implemented. Dashboard chart panels
are placeholders; request-event retention policy and a request-log
query/metrics API remain follow-up work. See the linked domain guides for
workflow details and [request logging design](docs/request_logging_design.md)
for the logging boundary.

## Tests

Run the backend regression tests with:

```sh
.venv/bin/python -m unittest discover -s tests -v
```
