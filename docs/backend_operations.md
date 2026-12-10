# Backend operations and configuration

This guide covers the current local Docker Compose deployment, configuration
inputs, and operational boundaries. Compose defaults are development-only;
they are not production credentials or a complete production deployment
recommendation.

## Local Compose lifecycle

Before starting Compose, copy the root [`.env.example`](../.env.example) to
`.env` and replace its credential placeholders with unique random values.
Compose reads `.env` for substitutions and passes the configured application
values into the backend and logger. This is different from `.env.development`,
which the backend loads when run directly; `.env.development.example` is the
template for that separate, non-container workflow. Do not commit the populated
`.env` file.

From the repository root:

```sh
cp .env.example .env
# Edit .env and replace credential placeholders.
docker compose up --build
```

Compose starts PostgreSQL, runs the one-shot Alembic migration service, starts
the request logger and backend, then starts the frontend. The default local
URLs are:

- Frontend: <http://localhost:3000>
- Backend OpenAPI docs: <http://localhost:8002/api/v1/docs>

`FRONTEND_PORT` and `BACKEND_PORT` set the host ports (3000 and 8002 by
default). If a port is occupied, Compose reports a bind error; select another
host port in `.env` and restart. Compose does not choose random host ports.
Internal service ports and names are fixed for container-to-container traffic.
PostgreSQL and the logger are internal-only in the supplied Compose
configuration.

Stop with Ctrl+C or `docker compose down`; the named database volume and
host-stored uploads are retained. `docker compose down --volumes` removes
the named database volume and its contents. It does not remove host-stored
uploads. Do not use the volume-removal option unless database destruction is
intended and backups are accounted for.

For source-code iteration, run `./dev-live.sh`. It bind-mounts the backend and
frontend source into development containers; Uvicorn and the React development
server reload changes without rebuilding application images. The first run
builds the frontend development image if it is missing. Rebuild images after
changing Python or JavaScript dependencies (for example, run
`docker compose -f compose.yaml -f compose.dev.yaml build backend logger migration frontend-dev`).
Migration-file changes also require rebuilding and rerunning the migration
service. When stopping or cleaning up this stack, include both Compose files,
for example: `docker compose -f compose.yaml -f compose.dev.yaml down`.

The root `dev-fast.sh` rebuilds/reuses the regular backend and frontend images
before starting those services. `dev-rebuild.sh` performs a no-cache build and
recreates migration, logger, backend, and frontend services. These scripts use
`docker compose` without `sudo`.

When running from WSL with Docker Desktop, enable the distro under Docker
Desktop's **Settings > Resources > WSL Integration**. If Compose reports that
`docker` cannot be found in the WSL 2 distro, enable integration and restart
Docker Desktop, then verify `docker version` shows both a client and server
before rerunning a development script.

## Configuration sources

When run directly, the backend loads `.env.development` when
`ENVIRONMENT=development`, or `.env.<ENVIRONMENT>` otherwise. Existing process
environment variables take precedence over values loaded from the file. For
Compose, the root `.env` and [`.env.example`](../.env.example) are the single
configuration source; Compose maps its values into the containers. Internal
addresses (`database`, `logger`) and their container ports are fixed by the
Compose network and should not be set to laptop-side `localhost` values.

The `Settings` model in [`app/utils/config.py`](../app/utils/config.py)
defines application settings. Compose supplies the fixed internal service
addresses and maps configurable root `.env` values into the containers:

| Variable | Required by app | Current Compose default / use |
|---|---:|---|
| `ENVIRONMENT` | No | `docker`; selects `.env.<ENVIRONMENT>` for direct backend configuration. |
| `API_V1_STR` | Yes | `/api/v1`; mounted prefix for API, docs, and OpenAPI. |
| `SERVER_HOST` | Yes | `0.0.0.0` in containers. |
| `SERVER_PORT` | Yes | `8000` in containers. |
| `POSTGRES_SERVER` | Yes | `database` in Compose. |
| `POSTGRES_PORT` | Yes | `5432` in Compose. |
| `POSTGRES_DB` | Yes | `testarray` in Compose; also a Compose interpolation variable. |
| `POSTGRES_USER` | Yes | `testarray` in Compose; also a Compose interpolation variable. |
| `POSTGRES_PASSWORD` | Yes | `testarray-local-only` in Compose. Replace outside isolated local development. |
| `DATABASE_URL` | No | Compose leaves this unset; the application safely builds a PostgreSQL URL from the `POSTGRES_*` fields. Direct runs or tests can set it explicitly when needed (for example, for SQLite). |
| `FRONTEND_ORIGINS` | No | Localhost origins using `FRONTEND_PORT` by default; set to the actual browser origin(s) for a domain/TLS deployment. |
| `SECURE_COOKIES` | No | `false` locally; set `true` when the app is served over HTTPS. |
| `ACCESS_TOKEN_EXPIRE_SECONDS` | No | `43200` seconds (12 hours); session-cookie maximum age. |
| `REQUEST_LOGGER_URL` | No | Fixed to `http://logger:8001` in Compose; direct-run processes use their own environment file. |
| `REQUEST_LOGGER_TOKEN` | Required for backend/logger | Configure the same secret for both services; replace the example value outside isolated local development. |
| `REQUEST_LOGGER_TIMEOUT_SECONDS` | No | `3`; positive request-event delivery timeout. |
| `REQUEST_LOGGER_RETRIES` | No | `2`; bounded retry count, allowed range 0–5. |
| `UPLOAD_DIR` | Yes | Fixed to `/data/uploads` inside the backend container; host location is configured by `UPLOADS_HOST_DIR`. |
| `CHUNK_SIZE` | Yes | `1048576` bytes by default. |
| `MAX_FILE_SIZE` | Yes | `107374182400` bytes (100 GiB) by default; enforced by the backend while streaming file uploads. |
| `ALLOWED_FILE_EXTENSIONS` | No | Code default allowlist: `.txt`, `.pdf`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.csv`, `.json`, `.xml`; changing it is not documented as an operator configuration. |
| `SUPERUSER_LOGIN` | Yes | `admin@example.test` in Compose; configured system account identity. |
| `SUPERUSER_PASSWORD` | Yes | `local-only-change-me` in Compose; replace outside isolated local development. |
| `FIRST_ADMIN_BOOTSTRAP_TOKEN` | No; required to run first-admin CLI | Empty in Compose unless supplied. Use a high-entropy secret of at least 32 characters and remove it after bootstrap. |

Compose also accepts these host-side variables:

| Variable | Default | Purpose |
|---|---|---|
| `FRONTEND_PORT` | `3000` | Host port mapped to frontend container port 80. |
| `BACKEND_PORT` | `8002` | Host port mapped to backend container port 8000. |
| `UPLOADS_HOST_DIR` | `./uploads` | Host directory mounted at `UPLOAD_DIR` (`/data/uploads` in Compose). |
| `UPLOADS_UID`, `UPLOADS_GID` | `1000`, `1000` | Backend container user/group IDs for writing the upload mount. |

The Compose file includes local-only credential defaults to make first startup
convenient. Set strong, unique deployment secrets, the actual
`FRONTEND_ORIGINS`, and secure-cookie behavior before exposing the service.
The browser-facing frontend and host-published backend ports are separate from
fixed internal service ports. The frontend proxies API requests to the backend
on the Compose network, so changing `FRONTEND_PORT` does not require changing
the upstream address. Nginx derives its request-body limit from `MAX_FILE_SIZE`
with 1 MiB reserved for multipart framing; the backend enforces the exact file
size while streaming uploads. Protect `.env` files and secret stores; do not
commit real credentials.

## Startup seed and first administrator

Backend startup synchronizes permission catalogs, project roles, platform
groups, platform users, environment shapes, and execution relationship types.
It does not seed synthetic demo clients, projects, catalog cases, or runs.
The [README](../README.md) documents the optional additive demo-data command.

To create the first human platform administrator, set
`FIRST_ADMIN_BOOTSTRAP_TOKEN` for the backend and run:

```sh
docker compose exec backend python -m app.backend.bootstrap.first_admin
```

The command prompts for the token and password, requires email confirmation,
and records a database completion marker. Remove the configured token and
restart the backend after successful setup. See
[platform administration design](./platform_administration_design.md) for
the policy and transaction details.

## Database and uploaded-file backups

The Compose database persists in the named `database-data` volume. Upload
bytes persist separately in the host directory selected by `UPLOADS_HOST_DIR`
(default `./uploads`). A database-only backup does not preserve uploaded
files, and an upload-directory copy alone does not preserve database metadata.
Back up both stores and retain them as one coordinated recovery point.

For a local logical PostgreSQL dump:

```sh
docker compose exec -T database sh -c \
  'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > testarray.sql
```

Archive the configured host upload directory with the organization's
approved backup tooling. Before a live copy, coordinate database and file
snapshots so attachment metadata and bytes represent a consistent recovery
point. Restrict access to backups because they contain user records, test
data, and potentially uploaded evidence.

No repository script automates backup retention or restore. Validate recovery
by restoring the SQL dump into an isolated PostgreSQL database and restoring
uploads into an isolated directory; verify application records and attachment
downloads before planning any production cutover. Do not test restoration by
overwriting the active database or uploads.

## Health and logging behavior

The logger health endpoint is `http://logger:8001/health` inside the Compose
network. The backend health check verifies that its HTTP port accepts a
connection; it is not a full database/API readiness guarantee. The frontend
container serves `/healthz`.

For API requests under the configured prefix, request-event delivery is
durable and synchronous. If delivery fails after bounded retries, the
middleware returns `503` with a request ID; an endpoint may already have
committed its business change before that response. Account for possible
ambiguous outcomes when retrying mutations. See
[request logging design](./request_logging_design.md). Event retention and a
query/metrics API are not implemented.

## Related runbooks and authority

- [Local quick start and feature scope](../README.md)
- [Configuration source](../app/utils/config.py)
- [Compose topology](../compose.yaml)
- [Database and migration status](./database_migrations.md)
