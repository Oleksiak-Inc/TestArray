# Backend architecture overview

This document records the cross-cutting architecture and design principles
that apply across the TestArray backend. Domain behavior is described in
separate documents so that each domain can evolve without making this overview
a second copy of its rules.

## Domain architecture documents

- [Identity](./architecture_identity.md): user accounts and platform groups.
- [Security](./architecture_security.md): authentication, sessions, and
  cross-cutting authorization rules.
- [Projects](./architecture_projects.md): clients, projects, memberships,
  roles, and project access.
- [Test catalog](./architecture_test_catalog.md): suites, cases, versions,
  categories, statuses, and catalog visibility.
- [Test execution](./architecture_test_execution.md): runs, executions,
  environment snapshots, attachments, and execution authorization.

## Application layers and communication

- **HTTP API:** `app/backend/api/v1` contains FastAPI routers, mounted under
  the configured `API_V1_STR` prefix.
- **Pydantic schemas:** `app/backend/schemas` defines validated request and
  response contracts.
- **Services:** `app/backend/services` implements application behavior and
  coordinates persistence.
- **Persistence:** `app/database/model` contains SQLAlchemy entities.
  Alembic migrations live in `app/database/alembic/versions`.

The API/service boundary follows the schema contract:

`caller -> Pydantic request -> API -> Pydantic service request -> service -> Pydantic service response -> API -> Pydantic API response -> caller`

The API validates incoming data and constructs Pydantic service-request
objects before calling service operations. Pass operation inputs—including
path IDs and authenticated actor IDs—through the appropriate request object;
do not call an operation with loose primitive arguments or a raw list of
primitive IDs. Operations called by the API return only Pydantic response
objects or lists of those objects, not ORM entities, primitive IDs, tuples,
or dictionaries. Service-internal query and validation helpers may use
internal persistence types, but are not API operations. Services do not
depend on HTTP request objects. The API maps service results to its outgoing
response schema. Keep these boundaries consistent when adding a workflow.

Each service owns the complete business operation and its contract, including
all persistence changes and transaction handling for that operation. Do not
split one operation across services by having a service call another domain
service to perform part of its work. A cross-domain operation is still
implemented and committed as one operation by its owning service; avoid
introducing a shared abstraction merely to hide or distribute that ownership.

## MVP query and authorization API contract

This is the approved MVP contract for the currently implemented API surface.
New endpoints should follow it; domain documents distinguish implemented
behavior from execution and catalog work that remains to be built.

- A service that supports entity queries exposes one query operation accepting
  a list of Pydantic query objects and returning a list of Pydantic response
  objects. A one-item lookup is represented by a one-item query list, not by a
  separate service method or return type.
- Query objects in the list are alternatives (OR); criteria within one query
  object are combined (AND). Results represent each matching entity once,
  even when multiple query objects or joins match it, and are returned in a
  deterministic order. An empty query list returns an empty list. A query
  object with no filters may request the normal paginated collection.
- Because the query input is a JSON list of Pydantic objects, the HTTP shape is
  a read-only `POST /<collection>/query` endpoint with a JSON request body.
  GET supports lists through repeated query parameters, but does not provide a
  standard representation for a list of structured query objects with
  per-object AND/OR grouping. The query route must not mutate state.
- Every successful API response uses a list payload. A one-item result is a
  one-item list; an operation with no result returns an empty list. This
  applies to query and mutation routes, not just reads. Error responses
  remain errors, not success-shaped lists. During refactoring, each
  authentication or command endpoint that does not naturally return an
  entity must be mapped explicitly to this response convention rather than
  silently exempted.
- No-match and not-visible reads return `200` with `[]`; they do not
  distinguish a nonexistent ID from an existing but inaccessible ID.
  Resource-specific GET routes that return one object are replaced by the
  corresponding collection query contract.
- A query service is not used to authorize an operation. Platform permission
  checks remain at the API gate, and project permission checks remain in the
  relevant service query/operation. Authorization continues to be derived
  from the authenticated identity and existing permission grants.

The authorization model is intentionally opaque to ordinary application
users for the MVP. Permission catalogs and their predefined grants are
controlled by hardcoded definitions and startup bootstrap, not user-facing
permission-management operations. There are no MVP APIs for creating or
editing permission definitions or assigning permissions to groups or roles.
Permission-catalog reads are not required for normal application workflows
and are omitted from the user-facing API. Group and project
role reads may remain, but creating or editing groups/roles is not an MVP
operation. Membership operations remain separate: users can still be added
to or removed from groups and projects where the relevant gates allow it.

## Approved refactor sequence

This sequence is approved and implemented for the current MVP surface.

1. **Finalize the contract and inventory.** Complete. Query objects are OR
   alternatives with AND criteria within each object, sent in a read-only
   `POST /<collection>/query` body. Pagination uses query parameters.
   Category lookup returns categories within visible suites, including
   categories with no cases. All successful API responses use list payloads.
2. **Narrow the authorization surface and preserve enforcement.** Complete.
   Keep
   permission definitions/grants in bootstrap and runtime checks in API
   gates or the relevant project-scoped service operations. Remove
   user-facing permission-catalog and permission-assignment operations;
   retain useful group/role reads and membership operations, but remove
   group/role create or edit operations. Correct the authentication/service
   boundary without moving authorization checks into permission CRUD/query
   services.
3. **Unify query and response contracts.** Complete for currently exposed
   entity queries and responses. Convert each relevant service to
   one list-of-query-objects operation returning response objects as a list.
   Convert API routes and frontend callers to the same list payload shape,
   replace single-resource lookup routes, and preserve the empty-list
   behavior for absent and invisible results. Handle pagination, stable
   ordering, and duplicate matches consistently.
4. **Finish operation boundaries and efficiency cleanup.** Complete. Preserve
   atomic status-set creation and all-or-nothing status population. Each
   status belongs to one set; status relink/unlink operations are removed.
   Suite creation creates an empty, optionally project-owned suite; categories
   belong to suites and may be
   empty; cases belong to one category. Draft edits update versions in place
   until an execution exists, after which edits append versions and case
   ownership/classification is fixed. Membership add/remove semantics remain
   outside this refactor.
5. **Test current contracts.** Add focused automated tests for backend
   validation, ownership, and lifecycle rules as the MVP contracts stabilize.
   Do not treat tests for superseded behavior as acceptance criteria.

### Shared project-scoped catalog visibility

`ProjectPermissionOperations` is the shared service base for project
permissions and project-scoped test-catalog visibility. It owns the common
membership/role/permission predicates and the query builders that apply those
predicates to suites, categories, cases, versions, and suite tips. Catalog
services that need this behavior inherit from this base and use its query
builders rather than reimplementing membership and visibility joins.

The query-builder contract is:

- `visible_test_suites_query(user_id)` returns active suites visible to the
  user, including suites with no categories or cases.
- `visible_categories_query(user_id)` returns all categories in those suites,
  including categories with no cases.
- `visible_test_cases_query(user_id)` returns distinct cases in visible,
  active suites that have a current tip.
- `visible_test_case_versions_query(user_id)` returns distinct versions for
  cases in visible, active suites; it includes the full version history, not
  just tips.
- `visible_test_suite_tip_query(user_id)` returns suite/case/current-tip rows
  with the category, project, and status-set data needed by suite reads.

Each query applies the same suite-scope rule: shared suites are visible,
while project-owned suites require the caller's `TEST_CATALOG_READ_SCOPED`
grant in that project. The platform `TEST_CATALOG_READ` gate remains the
API's responsibility. A visible suite's content is not partially filtered by
case-level project scope.

The base exposes query construction only; it does not commit, roll back, or
start a separate transaction. The concrete service owns the complete
operation and keeps its reads and writes in that operation's database
transaction. This prevents a shared visibility layer from splitting service
ownership or transaction boundaries. The root class is responsible for
project-scoped visibility, not unrelated catalog behavior such as validation,
version response mapping, or record creation.

## Python naming and abstraction

Do not define application classes, functions, methods, attributes, or local
variables with a single leading underscore. Prefer explicit names and
straightforward repetition over private helpers that make ownership or
service boundaries unclear. Python's required special names, including
double-underscore methods such as `__init__`, are language conventions and
are not covered by this rule.

## Cross-cutting principles

- **Authorization has distinct layers.** Platform permissions gate API
  operations; project permissions scope access to project-owned data.
  Passing one layer does not imply access through the other. See
  [Security](./architecture_security.md).
- **Authenticated identity comes from the authentication context.** Callers
  must not be allowed to spoof server-owned actor fields such as creator or
  updater IDs. Domain-specific exceptions and actor rules belong in the
  corresponding domain document.
- **Atomic operations use transactions.** When a workflow promises that
  multiple related records are created or changed together, all-or-nothing
  behavior must be enforced by its service transaction. Domain documents
  specify which workflows require this.
- **Distinguish implemented behavior from target design.** Persistence
  models do not imply that a complete API/service workflow exists. Domain
  documents identify known implementation gaps.
- **Do not treat an unrecreated migration as current schema authority.**
  Alembic may intentionally lag model changes while the initial database
  design is evolving. The project currently plans to recreate the initial
  migration separately; do not infer that a model change has a corresponding
  migration.

## Startup and configuration

`app/run.py` constructs the FastAPI application. Startup bootstraps
permission catalogs, project roles, platform groups, and configured platform
users; synthetic demo domain data is not seeded.

`app/utils/config.py` loads environment-specific configuration, including
database, API, cookie, upload, and bootstrap-user settings.

## Source locations

- [Application startup](../app/run.py)
- [API router registration](../app/backend/api/__init__.py)
- [Permission definitions](../app/backend/library/permissions_library.py)
- [Database models](../app/database/model)
