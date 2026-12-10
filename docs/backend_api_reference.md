# Backend API reference

This is a route index, not a copy of the full OpenAPI schema. The running
FastAPI application is authoritative for request and response fields,
validation constraints, and generated schemas:

- Interactive docs: `/<API_V1_STR>/docs`
- OpenAPI JSON: `/<API_V1_STR>/openapi.json`

In the default Compose configuration, `API_V1_STR=/api/v1` and the backend is
published at `http://localhost:8002` by default, so the docs are at
`http://localhost:8002/api/v1/docs` (the host port is configurable with
`BACKEND_PORT`). The frontend also proxies the API under its own origin at
`/api/`. The request logger is a separate internal service and is not
published to the host.

## Conventions

- Unless noted, routes below are under the configured `API_V1_STR` prefix.
- Successful JSON API operations return a list, including single-item
  mutations. Query endpoints accept filter objects and pagination as defined
  by their OpenAPI schemas. Query list objects are OR alternatives; fields
  within a filter object are ANDed.
- A platform permission is the API gate. Project-owned resources may
  additionally require project membership and the relevant project-scoped
  permission. The domain guides document those scope rules.
- `401` means missing or invalid session credentials; `403` means a
  platform or project authorization check denied access. Validation failures
  commonly return `400`; exact error schemas are in OpenAPI.
- File download is the exception to the JSON list-response convention.

## Authentication and identity

| Method and path | Access | Purpose |
|---|---|---|
| `POST /auth/login` | Public | Authenticate with email/password; sets the HTTP-only session cookie. |
| `POST /auth/logout` | Current session cookie | Revoke that session and clear the cookie. |
| `GET /sessions/current` | Current session cookie | Validate the current session. |
| `GET /users/me` | Current session cookie | Return current profile and effective platform permission codes. |
| `POST /users/register` | Public | Self-register an inactive account. |
| `POST /users` | `USER_WRITE` | Create a user through the administrative API. |
| `POST /users/query` | `USER_READ` | Query users. |
| `GET /users/search` | `USER_READ` | Search active users by email prefix; supports pagination. |
| `POST /admin/activate` | `USER_ACTIVATE` | Activate a user account. |
| `POST /groups/query` | `USER_GROUP_READ` | Query predefined platform groups and their permission summaries. |
| `POST /group-memberships/query` | `USER_GROUP_MEMBERS_READ` | Query user-to-group memberships. |
| `POST /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Add memberships from a list of actions. |
| `DELETE /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Remove memberships from a list of actions. |
| `PUT /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Atomically replace one user's complete group set. |

There are no user-facing routes for editing platform permission definitions
or group grants. Account lifecycle and platform group policy are described in
[identity architecture](./architecture_identity.md) and
[platform administration design](./platform_administration_design.md).

## Clients, projects, and membership

| Method and path | Access | Purpose |
|---|---|---|
| `POST /clients` | `CLIENT_WRITE` | Create a client, its first project, and the creator membership atomically. |
| `POST /clients/query` | `CLIENT_PROJECT_READ` | Query clients visible to the caller. |
| `PUT /clients/{client_id}` | `CLIENT_WRITE` | Update a client; path and body IDs must match. |
| `POST /projects` | `PROJECT_WRITE` | Create a project. |
| `POST /projects/query` | `CLIENT_PROJECT_READ` | Query projects visible to the caller. |
| `POST /project-users/query` | `PROJECT_MEMBERS_READ` | Query distinct users in readable projects. |
| `POST /project-roles/query` | `PROJECT_MEMBERS_READ` | Query predefined project roles. |
| `POST /project-memberships/query` | `PROJECT_MEMBERS_READ` | Query memberships in projects the caller may inspect. |
| `POST /project-memberships` | `PROJECT_MEMBERS_WRITE` | Add project memberships; project-scoped write permission is also enforced. |
| `PUT /project-memberships/roles` | `PROJECT_MEMBERS_WRITE` | Replace one user's roles in one project; an empty role list removes them. |

See [projects architecture](./architecture_projects.md) for role definitions,
scoped permission requirements, and visibility rules.

## Test catalog

| Method and path | Access | Purpose |
|---|---|---|
| `POST /test-suites` | `TEST_CATALOG_WRITE` | Create an empty, optionally project-owned suite. |
| `POST /test-suites/query` | `TEST_CATALOG_READ` | Query visible suites and their catalog trees. |
| `DELETE /test-suites/{test_suite_id}` | `TEST_CATALOG_WRITE` | Soft-delete a suite. |
| `POST /categories` | `TEST_CATALOG_WRITE` | Atomically create a non-empty list of categories. |
| `POST /categories/query` | `TEST_CATALOG_READ` | Query categories, including empty categories in visible suites. |
| `DELETE /categories/{category_id}` | `TEST_CATALOG_WRITE` | Delete an eligible empty category. |
| `POST /test-cases` | `TEST_CATALOG_WRITE` | Create a non-empty list of cases and their initial versions in one transaction; the response list follows request order. No backend list-size cap. |
| `POST /test-cases/fork` | `TEST_CATALOG_WRITE` | Copy a selected source version into a new case. |
| `POST /test-cases/query` | `TEST_CATALOG_READ` | Query visible cases, tips, and version histories. |
| `POST /test-cases/{test_case_id}/category` | `TEST_CATALOG_WRITE` | Change category while case lifecycle rules permit. |
| `POST /test-cases/{test_case_id}/versions` | `TEST_CATALOG_WRITE` | Edit a draft in place or append a version after use. |
| `POST /test-cases/{test_case_id}/rollback` | `TEST_CATALOG_WRITE` | Roll back according to version-use and history constraints. |
| `DELETE /test-cases/{test_case_id}/versions/{version_id}` | `TEST_CATALOG_WRITE` | Delete an eligible unused tip version. |
| `DELETE /test-cases/{test_case_id}` | `TEST_CATALOG_WRITE` | Delete an eligible case with no execution or fork references. |
| `POST /status-sets/query` | `TEST_CATALOG_READ` | Query global status sets. |
| `POST /status-sets` | `TEST_CATALOG_WRITE` | Create a status set and its initial statuses. |
| `POST /status-sets/populate` | `TEST_CATALOG_WRITE` | Add statuses to a status set. |
| `POST /environment-shapes/query` | `TEST_CATALOG_READ` | Query reusable environment shapes. |
| `POST /environment-shapes` | `TEST_CATALOG_WRITE` | Create an environment shape. |
| `POST /environment-shapes/update` | `TEST_CATALOG_WRITE` | Update an unused environment shape. |
| `POST /environment-shapes/delete` | `TEST_CATALOG_WRITE` | Delete an unused environment shape. |

Platform gates shown here are supplemented by catalog project-scope checks for
project-owned suites and descendants. See
[test catalog architecture](./architecture_test_catalog.md).

## Runs and executions

| Method and path | Access | Purpose |
|---|---|---|
| `POST /runs/query` | `TEST_EXECUTION_READ` | Query visible run summaries without execution details. |
| `POST /runs/with-executions/query` | `TEST_EXECUTION_READ` | Query accessible runs with latest execution state and linked test-case-version content; project-scoped execution-read permission applies, catalog-read permission is not additionally required for linked content. |
| `POST /runs/{run_id}/execution-filters/query` | `TEST_EXECUTION_READ` | Return whole-run filter options and progress counts, with linked execution data authorized by project-scoped execution-read permission. |
| `POST /runs/{run_id}/executions/query` | `TEST_EXECUTION_READ` | Return compact execution rows for a server-filtered, complete-environment-group window; cursors are bound to run and filters. `execution_state` supports `done`, `all`, `not_done`, caller-relative `ready`, and `running`. |
| `POST /runs/{run_id}/executions/refresh` | `TEST_EXECUTION_READ` | Revalidate visibility for the submitted execution IDs and return compact rows only when revisions changed. |
| `POST /runs` | `TEST_EXECUTION_SETUP_WRITE` and `TEST_CATALOG_READ` | Create a run with selected versions/environments atomically. |
| `POST /runs/populate` | `TEST_EXECUTION_SETUP_WRITE` and `TEST_CATALOG_READ` | Add executions to an open run atomically. |
| `POST /runs/{run_id}/start` | `TEST_EXECUTION_SETUP_WRITE` | Start a run and return its summary. |
| `POST /runs/{run_id}/done` | `TEST_EXECUTION_SETUP_WRITE` | Close a run; incomplete executions remain incomplete but locked, and running executions are stopped. |
| `POST /executions/get` | `TEST_EXECUTION_READ` | Retrieve full wizard execution state and its linked test-case-version content; project-scoped execution-read permission applies, catalog-read permission is not additionally required for linked content. |
| `POST /executions/export/csv` | `TEST_EXECUTION_READ` | Export selected accessible executions when given `execution_ids`, or every accessible execution in a run when given `run_id`. Exactly one target is required. |
| `POST /executions/{execution_id}/start` | `TEST_EXECUTION_WRITE` | Start an assigned execution in an open, started run. |
| `POST /executions/{execution_id}/pause` | `TEST_EXECUTION_WRITE` | Stop active-time accumulation and record the backend-assigned `Paused` state in a revision. |
| `POST /executions/{execution_id}/resume` | `TEST_EXECUTION_WRITE` | Resume active-time accumulation and record the backend-assigned `In progress` state in a revision. |
| `POST /executions/{execution_id}/complete` | `TEST_EXECUTION_WRITE` | Explicitly complete an eligible execution. |
| `POST /executions/history/query` | `TEST_EXECUTION_READ` | Query revision history and attachment presence. |
| `POST /executions/update` | `TEST_EXECUTION_WRITE` | Patch execution work and environment. |
| `POST /executions/assign` | `TEST_EXECUTION_WRITE` | Assign one or more eligible executions before start or while paused; running executions cannot be reassigned. |
| `POST /executions/invalidate` | `TEST_EXECUTION_WRITE` | Invalidate an execution and create its replacement. |
| `POST /executions/{execution_id}/attachments` | `TEST_EXECUTION_WRITE` | Upload an attachment; returns `201` and a list payload. |
| `POST /executions/attachments/query` | `TEST_EXECUTION_READ` | Query attachment metadata. |
| `GET /executions/attachments/{attachment_id}/download` | `TEST_EXECUTION_READ` | Download attachment bytes. |
| `POST /analytics/runs/{run_id}/categories/query` | `TEST_EXECUTION_READ` and `TEST_CATALOG_READ` | Aggregate current status counts by visible category plus completion and timing activity. Optional `completed_from`/`completed_to` date bounds scope completion and timing activity. |
| `POST /analytics/runs/{run_id}/environments/query` | `TEST_EXECUTION_READ` and `TEST_CATALOG_READ` | Aggregate current status counts by environment shape and environment values, plus completed and total execution counts. An execution is counted as done when it has a completion timestamp; this is independent of its user-defined status. Optional `completed_from`/`completed_to` date bounds scope done counts. |
| `POST /analytics/projects/{project_id}/runs/users/query` | `TEST_EXECUTION_READ` | Aggregate all-time execution denominators plus completion counts and active-time metrics, optionally scoped by completion-date bounds. |

Each execution route also enforces applicable project-scoped permissions
against the requested project's or run's project. Run creation/population
additionally checks catalog visibility for submitted versions. See
[test execution architecture](./architecture_test_execution.md).

The category aggregation additionally requires project-scoped
`TEST_CATALOG_READ_SCOPED` for any project-owned catalog suites represented
in the run. The project aggregation includes every run in the readable
project; it does not include catalog fields.

Metric definitions and interval-coverage semantics for the execution
aggregation routes are documented in the
[aggregation API plan](./aggregation_api_plan.md). Omitting both completion
date bounds returns all-time results.

## Operational endpoints

The separate logger application exposes `GET /health` and authenticated
`POST /events` on its internal service port (8001 in Compose). It does not
currently provide a query or metrics API. The frontend container exposes its
own `GET /healthz`; neither is part of the versioned backend API.

## Keeping this index current

Use the generated OpenAPI document for exact fields and response schemas.
Update this route index when a router is added, removed, or changes its
platform gate. Confirm project-scoped checks in the domain services and
domain architecture documents; a platform permission table alone is not the
complete authorization policy.
