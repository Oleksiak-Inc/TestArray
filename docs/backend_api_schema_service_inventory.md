# Backend API, schema, and service review inventory

> Point-in-time audit record. Reviewed as documentation on 2026-12-05, but the
> per-file findings and counts below have not been comprehensively re-audited
> against every current source file. Do not treat them as a current audit
> without rechecking each row. The refactor steps preserve their historical
> findings and outcomes.

This file records a multi-step review. Each file is a row, and each review
step is a column. Step 1 covers API authorization gates. Step 2 is the
Pydantic input/output review. Step 3 reviews service classes for public
helper/intermediate methods. Step 4 reviews schema design against pagination,
authenticated-caller, and conceptual-coherence principles. Later sections
include implementation records and test-plan history; those are not a
substitute for a fresh audit.

## Review steps

| Step | Scope |
|---|---|
| 1 | Review each API file for a permission dependency, allowing intentional self-service/session endpoints. |
| 2 | Review service operation inputs and outputs: business inputs must be carried by Pydantic request models (including collections of models), and outputs must be Pydantic response models (including collections of models). Constructors and internal collaborators are not public service data boundaries. |
| 3 | Review service classes for public helper/intermediate methods and underscore-prefixed methods; record exact pass/fail evidence. |
| 4 | Review schemas for shared pagination-model reuse, separation of caller-owned data from authentication-derived actor identity, and conceptual consistency across domains. |

## API files (19)

| File (repository path) | Step 1: permission-gate review |
|---|---|
| [`app/backend/api/__init__.py`](../app/backend/api/__init__.py) | Router composition only; it defines no endpoints. Included routers are reviewed in their own rows. |
| [`app/backend/api/admin/admin_ops.py`](../app/backend/api/admin/admin_ops.py) | **Pass.** `POST /admin/activate` requires `USER_ACTIVATE`. |
| [`app/backend/api/v1/identity/authentication.py`](../app/backend/api/v1/identity/authentication.py) | **Intentional self-service.** Login is public authentication; logout requires the caller's session cookie and revokes that session. |
| [`app/backend/api/v1/identity/platform_authorization.py`](../app/backend/api/v1/identity/platform_authorization.py) | Dependency helper, not a route module. `has_permission` first validates the session, then checks the requested platform permission and rejects absent grants. |
| [`app/backend/api/v1/identity/user.py`](../app/backend/api/v1/identity/user.py) | **Pass with intentional self-service.** User query/search require `USER_READ`; `POST /users` requires `USER_WRITE`; `/users/me` requires a valid session only; `/users/register` is public self-registration. |
| [`app/backend/api/v1/identity/user_group_members.py`](../app/backend/api/v1/identity/user_group_members.py) | **Pass.** Add/remove/replace require `USER_GROUP_MEMBERS_WRITE`; membership query requires `USER_GROUP_MEMBERS_READ`. |
| [`app/backend/api/v1/identity/user_groups.py`](../app/backend/api/v1/identity/user_groups.py) | **Pass.** Group query requires `USER_GROUP_READ`. |
| [`app/backend/api/v1/projects/clients.py`](../app/backend/api/v1/projects/clients.py) | **Pass.** Create/update require `CLIENT_WRITE`; query requires `CLIENT_PROJECT_READ`. |
| [`app/backend/api/v1/projects/projects.py`](../app/backend/api/v1/projects/projects.py) | **Pass.** Create requires `PROJECT_WRITE`; project query requires `CLIENT_PROJECT_READ`; project-user query requires `PROJECT_MEMBERS_READ` and handles project-level denial. |
| [`app/backend/api/v1/projects/project_members.py`](../app/backend/api/v1/projects/project_members.py) | **Pass.** Role and membership queries require `PROJECT_MEMBERS_READ`; membership assignment and role replacement require `PROJECT_MEMBERS_WRITE`. Services also enforce project-scoped authorization. |
| [`app/backend/api/v1/security/session.py`](../app/backend/api/v1/security/session.py) | **Intentional self-service.** Session validation uses the caller's cookie and validates that session; it does not require a platform permission. |
| [`app/backend/api/v1/test_catalog/__init__.py`](../app/backend/api/v1/test_catalog/__init__.py) | Package initializer only; it defines no endpoints. |
| [`app/backend/api/v1/test_catalog/categories.py`](../app/backend/api/v1/test_catalog/categories.py) | **Pass.** Create/delete require `TEST_CATALOG_WRITE`; query requires `TEST_CATALOG_READ`. Mutations also handle project-level denials. |
| [`app/backend/api/v1/test_catalog/environment_shapes.py`](../app/backend/api/v1/test_catalog/environment_shapes.py) | **Pass.** Query requires `TEST_CATALOG_READ`; create/update/delete require `TEST_CATALOG_WRITE`. |
| [`app/backend/api/v1/test_catalog/statuses.py`](../app/backend/api/v1/test_catalog/statuses.py) | **Pass.** Query requires `TEST_CATALOG_READ`; create/populate require `TEST_CATALOG_WRITE`. Write routes also explicitly depend on the session; this is redundant but consistent. |
| [`app/backend/api/v1/test_catalog/test_cases.py`](../app/backend/api/v1/test_catalog/test_cases.py) | **Pass.** Query requires `TEST_CATALOG_READ`; create accepts a Pydantic request list and returns ordered responses; create/fork/update/rollback/delete require `TEST_CATALOG_WRITE`. Mutations handle project-level denials. |
| [`app/backend/api/v1/test_catalog/test_suites.py`](../app/backend/api/v1/test_catalog/test_suites.py) | **Pass.** Query requires `TEST_CATALOG_READ`; create/delete require `TEST_CATALOG_WRITE`. Mutations handle project-level denials. |
| [`app/backend/api/v1/test_execution/__init__.py`](../app/backend/api/v1/test_execution/__init__.py) | Package initializer only; it defines no endpoints. |
| [`app/backend/api/v1/test_execution/runs.py`](../app/backend/api/v1/test_execution/runs.py) | **Pass (policy clarified).** Reading execution and its entire content, including test case content, requires `TEST_EXECUTION_READ` only. Execution state changes require `TEST_EXECUTION_WRITE`. Creating/populating a run requires both `TEST_EXECUTION_SETUP_WRITE` and `TEST_CATALOG_READ`, so a caller cannot reference test cases they are not authorized to read. Uploading an attachment requires `TEST_EXECUTION_WRITE`; querying or downloading attachments requires `TEST_EXECUTION_READ`. Project-scoped denials are also enforced in services. |

### Step 1 policy note

`TEST_EXECUTION_READ` grants access to the complete execution representation,
including the associated test case content. Run creation is a separate
trusted setup operation and checks both `TEST_EXECUTION_SETUP_WRITE` and
`TEST_CATALOG_READ`. Attachment upload is a write and requires execution
write; attachment metadata queries and downloads are reads and require
execution read.

## Schema files (20)

| File (repository path) | Step 4: schema design review |
|---|---|
| [`app/backend/schemas/common.py`](../app/backend/schemas/common.py) | **PASS.** `PaginationQueryParams` is reused by all query request models for consistent offset/limit defaults and validation. |
| [`app/backend/schemas/identity/authentication.py`](../app/backend/schemas/identity/authentication.py) | **PASS.** `LoginRequest` contains only caller-supplied credentials; `LoginServiceRequest` adds request metadata, not caller identity. No query pagination applies. |
| [`app/backend/schemas/identity/platform_authorization.py`](../app/backend/schemas/identity/platform_authorization.py) | **PASS with trust-boundary note.** `PlatformAuthorizationRequest` and `UserPermissionsRequest` contain user IDs but are internal service/dependency inputs, not caller body models; call sites derive those IDs from the validated session/current user. Keep them out of public request bodies. |
| [`app/backend/schemas/identity/user.py`](../app/backend/schemas/identity/user.py) | **PASS.** Public activation data is separate from the actor ID, which is added in `UserActivationServiceRequest`. Query and search requests inherit the shared pagination template; query filters and pagination are Pydantic request data. |
| [`app/backend/schemas/identity/user_group_members.py`](../app/backend/schemas/identity/user_group_members.py) | **PASS.** Public membership `user_id` fields identify target members; actor identity is separate where needed. The query request inherits shared pagination and the API accepts it as Pydantic data. |
| [`app/backend/schemas/identity/user_groups.py`](../app/backend/schemas/identity/user_groups.py) | **PASS.** `UserGroupFilterParams.user_id` is a requested member filter, not caller identity. Query request pagination is inherited from the shared template and carried in the Pydantic request. |
| [`app/backend/schemas/projects/clients.py`](../app/backend/schemas/projects/clients.py) | **PASS.** `creator_id`/`user_id` occur on service requests and are supplied by authenticated context, not public query input. Query requests inherit shared pagination and carry it as Pydantic data. |
| [`app/backend/schemas/projects/project_members.py`](../app/backend/schemas/projects/project_members.py) | **PASS.** Public `user_id` fields identify target members; `requester_id` is added in trusted service requests. Query requests inherit shared pagination and carry it as Pydantic data. |
| [`app/backend/schemas/projects/project_roles.py`](../app/backend/schemas/projects/project_roles.py) | **PASS.** `ProjectRoleQueryRequest` inherits the shared pagination template, and the API accepts filters and pagination in the Pydantic request. |
| [`app/backend/schemas/projects/projects.py`](../app/backend/schemas/projects/projects.py) | **PASS.** `creator_id` in a filter is a project attribute, not caller identity; actor IDs on service requests are supplied by authentication. Both query request models inherit shared pagination and carry it as Pydantic data. |
| [`app/backend/schemas/security/session.py`](../app/backend/schemas/security/session.py) | **PASS.** Session secrets are caller credentials; user IDs occur in service results/responses, not caller-supplied operation data. No query pagination applies. |
| [`app/backend/schemas/test_catalog/categories.py`](../app/backend/schemas/test_catalog/categories.py) | **PASS.** User ID is confined to the service request and supplied from authenticated context. The query request inherits shared pagination and carries filters and pagination as Pydantic data. |
| [`app/backend/schemas/test_catalog/environment_shapes.py`](../app/backend/schemas/test_catalog/environment_shapes.py) | **PASS.** Query filters contain only shape criteria, and the query request inherits shared pagination; the API accepts both in the Pydantic request. |
| [`app/backend/schemas/test_catalog/status_sets.py`](../app/backend/schemas/test_catalog/status_sets.py) | **PASS.** Query filters contain no caller identity, and the query request inherits shared pagination; the API accepts both in the Pydantic request. |
| [`app/backend/schemas/test_catalog/statuses.py`](../app/backend/schemas/test_catalog/statuses.py) | **PASS.** No query operation/model or caller identity is defined here; create/populate inputs describe status-set data and outputs are response models. |
| [`app/backend/schemas/test_catalog/test_case_versions.py`](../app/backend/schemas/test_catalog/test_case_versions.py) | **PASS.** Version edit/rollback caller data is separated from `user_id` added in the service request models. No query pagination applies in this file. |
| [`app/backend/schemas/test_catalog/test_cases.py`](../app/backend/schemas/test_catalog/test_cases.py) | **PARTIAL.** Create-many service requests contain a list of existing caller-data models and receive `user_id` from authenticated context; target test-case/version IDs remain caller data. Query requests inherit shared pagination. Delete service DTOs still combine route data and actor ID directly rather than extending a caller-data model. |
| [`app/backend/schemas/test_catalog/test_suites.py`](../app/backend/schemas/test_catalog/test_suites.py) | **PARTIAL.** Create separates caller data from authenticated `user_id`; delete's service model combines route ID and actor ID without a corresponding caller-data model. Query requests inherit shared pagination, but the filter model still differs in strict-extra configuration from several peer filters. |
| [`app/backend/schemas/test_execution/__init__.py`](../app/backend/schemas/test_execution/__init__.py) | **N/A.** Package initializer; no schema definitions. |
| [`app/backend/schemas/test_execution/runs.py`](../app/backend/schemas/test_execution/runs.py) | **PARTIAL.** Query requests inherit shared pagination and carry it as Pydantic data. Most caller request models are extended with authenticated `user_id` in service DTOs; direct service DTOs for start/complete and attachment operations should follow the same explicit caller-data-plus-auth-context pattern. |

### Step 4 summary

The pagination-template remediation is complete: every query request model
inherits `PaginationQueryParams`, and API query handlers accept filters and
pagination together as Pydantic request data. Service request models extend
these query requests where trusted actor context is required. The user email
search endpoint remains a GET and binds its query parameters through a
Pydantic dependency model.

The caller-identity boundary is otherwise sound in the reviewed API paths:
actor/requester IDs on `*ServiceRequest` models are assembled from validated
session/permission dependencies. IDs such as `user_id` in membership action
models and `assigned_to` in execution assignment models identify target
resources, not the caller. Preserve that distinction; don't remove legitimate
target filters/IDs or response identity fields.

Conceptual coherence is uneven: request/service-request pairs are modeled
consistently in some domains, while other service DTOs combine route fields and
actor identity directly; query filter models mix `BaseSchema` and `BaseModel`,
and `extra="forbid"` is applied selectively. These are consistency findings,
not independent correctness defects absent a stricter shared policy.

## Service files (22)

| File (repository path) | Step 1: API permission-gate review | Step 2: Pydantic input/output review | Step 3: service-method surface review |
|---|---|---|---|
| [`app/backend/services/utils/project_permissions.py`](../app/backend/services/utils/project_permissions.py) | Not applicable; shared collaborator, not an API router. | **N/A (internal collaborator).** `projects_with_permission` accepts an integer and permission enum and returns a SQLAlchemy `Query`; `require_projects` accepts a set of IDs and returns `None`. These are internal query/authorization operations, not public service data boundaries. | **N/A.** `ProjectPermissionQueries` exposes only the two explicit shared operations `projects_with_permission` and `require_projects`. Service classes compose it rather than inheriting its methods. |
| [`app/backend/services/test_catalog/visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py) | Not applicable; module-level query functions, not an API router or service class. | **N/A (internal query functions).** Functions accept SQLAlchemy sessions, collaborator instances, and scalar IDs; they return SQLAlchemy `Query` objects, ORM rows, or `None`, not service response models. | **N/A.** Catalog visibility and suite-write query functions are module-level; they do not add helper methods to service instances. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Not applicable; service file. | **PASS.** `activate_user` and `deactivate_user` accept `UserActivationServiceRequest` (including actor identity) and return `ActionResponse`. | **PASS.** `activate_user` and `deactivate_user` are account operations; constructor only assigns `self.db`. No helper methods remain on the service surface. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Not applicable; service file. | **PASS.** `login` accepts `LoginServiceRequest` and returns `LoginResponse`; invalid credentials raise `InvalidCredentialsError`, mapped to the existing 401 response by the API. | **PASS.** `login` is the service operation; constructor only assigns `self.db`. Persistence and transaction operations call `self.db` directly. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | Not applicable; helper file. | **N/A (internal helper).** `record_platform_admin_audit` accepts scalar values and `dict[str, Any]` states and returns `None`; it is not a public service operation. | **N/A (module function).** `record_platform_admin_audit` is a module-level helper, not a method exposed by a service class. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Not applicable; service file. | **PASS.** `permissions_for_user` accepts `UserPermissionsRequest` and returns `UserPermissionsResponse`; `has_permission` remains model-in/model-out. | **PASS.** `has_permission` and `permissions_for_user` are service operations; constructor only assigns `self.db`. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Not applicable; service file. | **PASS.** Search and query accept `UserSearchServiceRequest` and `UserQueryServiceRequest`; all operations return `UserResponse` models or lists. | **PASS.** `search_by_email_prefix`, `query`, `create`, `update`, and `update_password` are service operations. First-admin bootstrap now creates its user directly inside its transaction; `create_in_transaction` has been removed. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Not applicable; service file. | **PASS.** Query, assign, remove, and replacement each accept one Pydantic service request (including actor context where needed) and return Pydantic response models or lists. | **PASS.** `query`, `assign`, `remove`, and `replace_user_groups` are the only operations; group snapshots and audit-change recording are inlined into the membership operations. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Not applicable; service file. | **PASS.** `query` accepts `UserGroupQueryServiceRequest` with filters and pagination and returns `list[UserGroupResponse]`. | **PASS.** `query` is the service operation; constructor only assigns `self.db`. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Not applicable; service file. | **PASS.** `query` accepts `ClientQueryServiceRequest`; create/update already accept request models. All operations return `ClientResponse` models or lists. | **PASS.** `query`, `create`, and `update` are its service operations; project authorization is composed through `ProjectPermissionQueries`, not inherited as service methods. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Not applicable; service file. | **PASS.** Query accepts `ProjectMemberQueryServiceRequest`; assignment and role replacement already accept service request models. All return response models or lists. | **PASS.** `query`, `assign_users`, and `replace_user_roles` are its service operations; project authorization is composed through `ProjectPermissionQueries`. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/projects/project_roles.py) | Not applicable; service file. | **PASS.** `query` accepts `ProjectRoleQueryServiceRequest` and returns `list[ProjectRoleResponse]`. | **PASS.** `query` is the service operation; no helper methods or inherited operations remain. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects/projects.py) | Not applicable; service file. | **PASS.** Project and project-user queries accept their respective Pydantic service requests; all operations return Pydantic response models or lists. | **PASS.** `query`, `query_users`, and `create` are its service operations; project authorization is composed through `ProjectPermissionQueries`. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | Not applicable; service file. | **PASS.** Both operations accept `SessionSecret`; revoke returns `SessionRevokeResult`, and validate returns Pydantic `SessionValidationResult`. Unknown or inactive outcomes are represented in models, not as `None` or a dataclass. | **PASS.** `revoke` and `validate` are the session operations; `SessionValidationResult` is a data type, not a helper method. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | Not applicable; service file. | **PASS.** Create-many, query, and delete accept Pydantic service requests carrying user identity, filters, and pagination as applicable; all return response models or lists. | **PASS.** `create_many`, `query`, and `delete` are its service operations; visibility and permission operations are called from separate modules/collaborators. |
| [`app/backend/services/test_catalog/environment_shapes.py`](../app/backend/services/test_catalog/environment_shapes.py) | Not applicable; service file. | **PASS.** `query`, `create`, `update`, and `delete` each accept one Pydantic request model and return `EnvironmentShapeResponse` or a list of those models. | **PASS.** `query`, `create`, `update`, and `delete` are the service operations; schema validation is inlined into `create` and `update`. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | Not applicable; service file. | **PASS.** Query accepts `StatusSetQueryServiceRequest`; create/populate use Pydantic requests and all operations return Pydantic response models or lists. | **PASS.** `query`, `create`, and `populate` are the service operations; no helper methods or inherited operations remain. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | Not applicable; service file. | **PASS.** Query accepts `TestCaseQueryServiceRequest`; create-many accepts a Pydantic list service request with authenticated user context; other operations accept Pydantic service requests and return Pydantic response models. | **PASS.** `create` delegates one item to `create_many`; create-many validates and persists the request list transactionally and returns responses in request order. Query, edit-version, category-update, fork, rollback, version-delete, and case-delete behavior remains in their existing operations. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | Not applicable; service file. | **PASS.** Query accepts `TestSuiteQueryServiceRequest`; create/delete use Pydantic service requests and all operations return Pydantic response models or lists. | **PASS.** Only `query`, `create`, and `delete` remain; filtering, summaries, version mapping, and history ordering are inlined into those operations. |
| [`app/backend/services/test_execution/__init__.py`](../app/backend/services/test_execution/__init__.py) | Not applicable; package initializer. | **N/A.** No service operations. | **N/A.** No service class or methods. |
| [`app/backend/services/test_execution/executions.py`](../app/backend/services/test_execution/executions.py) | Not applicable; service file. | **PASS.** Every operation accepts one Pydantic `...ServiceRequest` and returns a Pydantic response model or a list of response models. | **PASS.** Only `get`, attachment operations, execution assignment/state operations, and `history` remain; locking, revision creation/lookup, environment validation, and response mapping are inlined into their callers. |
| [`app/backend/services/test_execution/runs.py`](../app/backend/services/test_execution/runs.py) | Not applicable; service file. | **PASS.** `create`, `populate`, `query`, `start`, and `done` each accept one Pydantic service request model and return a Pydantic response model or a list of response models. | **PASS.** Only `create`, `populate`, `query`, `start`, and `done` remain; setup validation, execution-data construction, revision creation, and execution-version response mapping are inlined into their callers. |

### Step 2 status

**Review complete:** all 18 concrete service classes now pass the Step 2
boundary criterion. The four shared collaborator/helper/package files remain
N/A because they are not public service operation boundaries; their internal
SQLAlchemy/helper contracts are described in their rows. Pydantic list
responses count as model outputs. No operation uses `None` or a non-Pydantic
wrapper as its return value.

### Step 2 remediation (applied)

Service-level Pydantic request/result models now enforce one request object
per service operation and Pydantic responses on every return path. API handlers
assemble service requests from the existing body/query values and authenticated
actor context; existing HTTP request/response shapes are preserved.

| Service file | Applied changes |
|---|---|
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Add an admin activation service request extending `UserActivationRequest` with `actor_user_id`; change `activate_user` and `deactivate_user` to accept that one request. Update [`app/backend/api/admin/admin_ops.py`](../app/backend/api/admin/admin_ops.py) to construct it from the body and permission dependency. Keep the existing `ActionResponse` result. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Add `LoginServiceRequest` extending `LoginRequest` with optional `user_agent` and `ip_address`; accept only that model. Replace the `None` failure result with an explicit authentication failure exception, mapped to the same 401 response in [`app/backend/api/v1/identity/authentication.py`](../app/backend/api/v1/identity/authentication.py). Keep `LoginResponse` for successful results. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Add a Pydantic service request for `permissions_for_user` and a Pydantic response carrying `permissions: list[str]`. Update [`app/backend/api/v1/identity/user.py`](../app/backend/api/v1/identity/user.py) to construct the request and place the returned permissions list into `CurrentUserResponse`. Leave the already model-based `has_permission` contract as-is. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Add one service request model for email-prefix search with pagination, and one for user queries with filters and pagination. Update the search and query handlers in [`app/backend/api/v1/identity/user.py`](../app/backend/api/v1/identity/user.py) to construct those models. Keep `UserResponse` (and its list form) unchanged. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Add a query service request containing filters and pagination; add mutation service requests containing actions plus `actor_user_id`, and a replacement service request containing the replacement body fields plus actor ID. Construct these in [`app/backend/api/v1/identity/user_group_members.py`](../app/backend/api/v1/identity/user_group_members.py). Preserve existing response models and mutation behavior. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Add a query service request bundling filters, offset, and limit; update [`app/backend/api/v1/identity/user_groups.py`](../app/backend/api/v1/identity/user_groups.py) to pass one request object. Keep the existing `list[UserGroupResponse]` result. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Add a client query service request bundling filters, `user_id`, offset, and limit. Update [`app/backend/api/v1/projects/clients.py`](../app/backend/api/v1/projects/clients.py) to build it from the existing query parameters and permission context. Keep create/update request and response models unchanged. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Add a query service request bundling filters, `requester_id`, offset, and limit. Update [`app/backend/api/v1/projects/project_members.py`](../app/backend/api/v1/projects/project_members.py) to construct it from the existing query and permission context. Existing mutation service requests and response models already satisfy the boundary. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/projects/project_roles.py) | Add a role query service request bundling filters, offset, and limit; update the role query handler in [`app/backend/api/v1/projects/project_members.py`](../app/backend/api/v1/projects/project_members.py) to pass one model. Keep `list[ProjectRoleResponse]`. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects/projects.py) | Add separate project and project-user query service request models, each bundling its filters, requester/user ID, and pagination. Update both query handlers in [`app/backend/api/v1/projects/projects.py`](../app/backend/api/v1/projects/projects.py) to construct them. Keep project creation and response models unchanged. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | Keep `SessionSecret` as the Pydantic input. Replace the service-local dataclass with a Pydantic validation-result model containing the validation response and `session_id`. Add a Pydantic revoke-result model whose optional session response represents an unknown/already-ended session without returning `None`. Update [`app/backend/api/v1/security/session.py`](../app/backend/api/v1/security/session.py) and [`app/backend/api/v1/identity/authentication.py`](../app/backend/api/v1/identity/authentication.py) to inspect those model fields and preserve current 401/cookie behavior. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | Add service request models for create-many, query, and delete, bundling category inputs/filters with user ID and pagination as applicable. Update [`app/backend/api/v1/test_catalog/categories.py`](../app/backend/api/v1/test_catalog/categories.py) to construct them. Keep existing category response models and list shape. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | Add a query service request bundling filters, offset, and limit; update [`app/backend/api/v1/test_catalog/statuses.py`](../app/backend/api/v1/test_catalog/statuses.py) to pass it. `create` and `populate` already use Pydantic request/response models and remain unchanged. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | Add a query service request bundling filters, `user_id`, offset, and limit. Update the query handler in [`app/backend/api/v1/test_catalog/test_cases.py`](../app/backend/api/v1/test_catalog/test_cases.py); also update internal service-to-service query calls in this file to construct the request model. Leave the other request/response model contracts unchanged. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | Add a query service request bundling filters, `user_id`, offset, and limit; update the query handler in [`app/backend/api/v1/test_catalog/test_suites.py`](../app/backend/api/v1/test_catalog/test_suites.py) to construct it. Keep create/delete request and response models unchanged. |

#### Verification

The service/API boundary audit confirms one Pydantic request model per operation
and Pydantic response models (or lists of response models) for all 63 service
operations. The 13 affected API modules import successfully. Automated tests
were not run or modified, per repository instructions. Existing tests still use
old service signatures in
[`test_admin.py`](../tests/backend/services/test_admin.py),
[`test_authentication.py`](../tests/backend/services/identity/test_authentication.py),
[`test_categories.py`](../tests/backend/services/test_catalog/test_categories.py),
[`test_clients.py`](../tests/backend/services/projects/test_clients.py),
[`test_platform_authorization.py`](../tests/backend/services/identity/test_platform_authorization.py),
[`test_projects.py`](../tests/backend/services/projects/test_projects.py),
[`test_project_roles.py`](../tests/backend/services/projects/test_project_roles.py),
[`test_test_cases.py`](../tests/backend/services/test_catalog/test_test_cases.py),
[`test_test_suites.py`](../tests/backend/services/test_catalog/test_test_suites.py),
[`test_user.py`](../tests/backend/services/identity/test_user.py),
[`test_user_group_members.py`](../tests/backend/services/identity/test_user_group_members.py),
and [`test_user_groups.py`](../tests/backend/services/identity/test_user_groups.py);
they require separate migration before they can validate the new service
contracts.

### Step 3 summary

**Current outcomes:** All concrete service classes pass the Step 3
method-surface review. Their methods are service operations; no leading
underscore methods or equivalent intermediate helpers remain.
`ProjectPermissionQueries` retains its two explicit shared query operations by
design. The audit recorder and catalog visibility functions remain
module-level, and the test-execution package initializer defines no methods.

### Step 4: `BaseOperations` refactor (applied; historical snapshot)

Removed `BaseOperations` and its thin persistence wrappers without changing
transaction boundaries. Each concrete service now owns an initializer that
assigns `self.db = db`; SQLAlchemy session methods are called directly.
At this point in the refactor, `ProjectPermissionOperations` inheritance and
its query/authorization helpers remained unchanged. That design was later
replaced by the Step 7 collaborator rebuild below.

The per-file changes below have been applied. This resolves the persistence
wrapper finding throughout the concrete services. The permission mixin
mentioned in this historical snapshot was subsequently removed in Step 7.

Step 3 row outcomes affected by this refactor: `AdminService`,
`AuthenticationService`, `PlatformAuthorizationService`, `UserGroupsService`,
`ProjectRoleService`, `SessionService`, and `StatusesService` now pass this
method-surface check. `UserService`, `UserGroupMembersService`, and
`EnvironmentShapesService` still fail because of local intermediate methods.
`ClientService`, `ProjectMembersService`, `ProjectService`, `CategoryService`,
`TestCaseService`, `TestSuiteService`, `ExecutionService`, and `RunService`
were then recorded as failing because of inherited permission helpers; Step 7
replaces that failure with composed query operations. The `BaseOperations`
module has been deleted.

The Step 3 row findings above are the original pre-refactor review. The
outcomes in this Step 4 amendment supersede any `BaseOperations`-only failure
recorded there.

| File (repository path) | Refactor plan |
|---|---|
| [`app/backend/services/utils/project_permissions.py`](../app/backend/services/utils/project_permissions.py) | The original mixin design was later replaced in Step 7 by the composed `ProjectPermissionQueries` collaborator. |
| [`app/backend/services/test_catalog/visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py) | Catalog visibility query construction was later moved to module-level functions in Step 7. |
| `app/backend/services/utils/service.py` (deleted) | Historical note: delete after all `BaseOperations` imports, inheritance, and wrapper calls have been removed. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.commit()` and `self.rollback()` with `self.db.commit()` and `self.db.rollback()`. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | No change: module-level helper receives and uses `db` directly; it does not inherit from `BaseOperations`. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.add(user).commit()` with direct `self.db.add(user)` then `self.db.commit()`, and replace remaining `self.commit()`/`self.rollback()` calls with direct session calls. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.add(...)`, `self.delete(...)`, and `self.commit()` with direct `self.db.add(...)`, `self.db.delete(...)`, and `self.db.commit()`. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. Replace `self.rollback()` with `self.db.rollback()` and `self.commit().refresh(client)` with sequential `self.db.commit()` and `self.db.refresh(client)`. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/projects/project_roles.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects/projects.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. Replace `self.rollback()` with `self.db.rollback()`. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | Remove `BaseOperations` inheritance/import; change the existing constructor to assign `self.db = db`. Replace `self.commit().refresh(session)` with sequential `self.db.commit()` and `self.db.refresh(session)`. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/test_catalog/environment_shapes.py`](../app/backend/services/test_catalog/environment_shapes.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | Remove `BaseOperations` inheritance/import; change the existing constructor to assign `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | Keep `ProjectPermissionOperations` inheritance; change the existing constructor to assign `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/test_execution/__init__.py`](../app/backend/services/test_execution/__init__.py) | No change: package initializer defines no service class and does not use `BaseOperations`. |
| [`app/backend/services/test_execution/executions.py`](../app/backend/services/test_execution/executions.py) | Keep `ProjectPermissionOperations` inheritance; change the existing constructor to assign `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/test_execution/runs.py`](../app/backend/services/test_execution/runs.py) | Keep `ProjectPermissionOperations` inheritance; change the existing constructor to assign `self.db = db` without calling `super()`. No wrapper calls to replace. |

During implementation, preserve each method's current transaction ordering,
exception behavior, and return values. This plan addressed the
`BaseOperations` persistence-wrapper surface. The original permission-helper
design was superseded by Step 7; service-local helper findings remain open.

### Step 5: service test plan

These are service-level test scenarios. Their initial implementation uses a
scripted SQLAlchemy-session stand-in and exercises service operations without
requiring a database server. This is unit coverage of service decisions,
responses, and transaction calls, not database integration coverage.

| File (repository path) | Planned service tests |
|---|---|
| [`app/backend/services/utils/project_permissions.py`](../app/backend/services/utils/project_permissions.py) | Verify scoped permission query construction, allowed and denied project sets, and empty-set no-op behavior. |
| [`app/backend/services/test_catalog/visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py) | Verify active-suite and project-scope filters remain consistent for suites, categories, cases, versions, and suite tips; verify suite write checks distinguish shared from project-owned suites. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Verify activating an inactive user updates activation state; deactivation updates state, revokes that user's active sessions, and records the expected audit event. Cover unknown users and already-active/inactive states according to the service contract. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Verify valid credentials for an active user create a persisted session and return the expected login response; invalid credentials and inactive users must not create sessions. Cover commit failure/rollback if the method handles it. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | Verify the helper persists an audit record with the supplied actor, action, target, and change details, and that the caller's session controls commit/rollback rather than the helper committing independently. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Verify effective permissions combine direct group grants as designed, `permissions_for_user` returns the expected permission set, and `has_permission` is true only when the requested permission is effective. Cover users with no groups and nonexistent users per the contract. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Cover email-prefix search and query filtering/pagination; create and update response/persistence; password updates storing a hash rather than plaintext; validation/conflict errors; first-admin bootstrap creation remains inside the bootstrap-owned transaction. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Verify query results; assignment, removal, and full replacement produce exactly the requested memberships; duplicate/no-op requests behave consistently; invalid user/group references fail without partial changes; and successful changes record the expected audit snapshots. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Verify group querying returns the expected groups and stable pagination/filter behavior, including the empty-result case. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Verify client query filters and pagination, creation of a client and its associated project data, and updates returning refreshed values. Cover uniqueness/validation failures and ensure failed writes roll back without partial state. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Verify membership query visibility; assigning users and replacing roles produce the exact membership/role set; duplicate or invalid assignments are handled per contract; and unauthorized project access is rejected without writes. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/projects/project_roles.py) | Verify role queries return the correct roles, including filtering and empty results, without mutating role data. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects/projects.py) | Verify project query and user visibility filters, creation persists the project and expected related defaults, and failures roll back incomplete project creation. Cover empty and inaccessible results. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | Verify revocation ends a matching active session and returns the expected response; unknown/already-ended sessions are handled per contract. Verify validation distinguishes valid, expired, revoked, and unknown secrets and returns the correct user/session context. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | Verify bulk creation and query visibility/filtering, deletion of an allowed category, and rejection of inaccessible or non-deletable categories without unintended changes. |
| [`app/backend/services/test_catalog/environment_shapes.py`](../app/backend/services/test_catalog/environment_shapes.py) | Verify valid contracts can be created/updated, malformed contracts are rejected, query returns expected shapes, and deletion handles referenced/inaccessible shapes according to the service contract. Assert failures do not leave partial writes. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | Verify querying, creating, and populating status sets; duplicate names/statuses retain the documented first-occurrence behavior and response shape; invalid input leaves no partial records. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | Cover create/query and version lifecycle operations (edit, category update, fork, rollback, version deletion, case deletion); verify version history/tip responses, project visibility and write authorization, required status/environment references, and refusal to delete versions/cases that are still referenced by executions or forks. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | Verify create/query filtering, ordering, pagination, and response summaries; confirm visibility rules are respected; cover deletion behavior for missing, inaccessible, or referenced suites and ensure failures do not partially mutate data. |
| [`app/backend/services/test_execution/__init__.py`](../app/backend/services/test_execution/__init__.py) | No service tests planned: the package initializer defines no service behavior. Import/package wiring is covered by the relevant execution service imports. |
| [`app/backend/services/test_execution/executions.py`](../app/backend/services/test_execution/executions.py) | Cover execution retrieval/history and revision data; assignment, invalidation, start, update, completion, and attachment flows; verify state-transition guards, required project/test-case visibility checks, attachment read/write behavior, and rollback on invalid or failed writes. |
| [`app/backend/services/test_execution/runs.py`](../app/backend/services/test_execution/runs.py) | Cover run creation/population with valid and inaccessible test-case versions, query filtering, start/done state transitions, and result aggregation. Verify invalid references or transitions are rejected without partial run/group/execution records. |

### Step 6: implemented service tests

The test files mirror the backend service concern directories and filenames.
The current tests use Python's built-in `unittest`; no test-runner dependency
was added. The application models use PostgreSQL `JSONB`, so the test suite
does not substitute SQLite for PostgreSQL and does not claim database
integration coverage.

| Service inventory entry | Test implementation |
|---|---|
| [`app/backend/services/utils/project_permissions.py`](../app/backend/services/utils/project_permissions.py) | [tests/backend/services/utils/test_project_permissions.py](../tests/backend/services/utils/test_project_permissions.py) — query join structure, scoped permission grant/denial, and empty-project behavior. |
| [`app/backend/services/test_catalog/visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py) | [tests/backend/services/test_catalog/test_visibility_queries.py](../tests/backend/services/test_catalog/test_visibility_queries.py) — active-suite and scope filters, joins, tip visibility, locking lookup, and suite write scope. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | [tests/backend/services/test_admin.py](../tests/backend/services/test_admin.py) — activation, deactivation/session expiration, audit recording, and unknown-user handling. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | [tests/backend/services/identity/test_authentication.py](../tests/backend/services/identity/test_authentication.py) — successful active-user login and inactive-user rejection. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | [tests/backend/services/identity/test_platform_admin_audit.py](../tests/backend/services/identity/test_platform_admin_audit.py) — audit payload fields and caller-owned transaction behavior. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | [tests/backend/services/identity/test_platform_authorization.py](../tests/backend/services/identity/test_platform_authorization.py) — effective permission listing and absent-permission result. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | [tests/backend/services/identity/test_user.py](../tests/backend/services/identity/test_user.py) — empty prefix search, password hashing/persistence, and missing-user behavior. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | [tests/backend/services/identity/test_user_group_members.py](../tests/backend/services/identity/test_user_group_members.py) — no-op, invalid-user rejection, and deduplicated assignment. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | [tests/backend/services/identity/test_user_groups.py](../tests/backend/services/identity/test_user_groups.py) — permission-summary mapping and empty filters. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | [tests/backend/services/projects/test_clients.py](../tests/backend/services/projects/test_clients.py) — missing creator-role rollback and empty query. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | [tests/backend/services/projects/test_project_members.py](../tests/backend/services/projects/test_project_members.py) — missing-project rejection and empty assignment. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/projects/project_roles.py) | [tests/backend/services/projects/test_project_roles.py](../tests/backend/services/projects/test_project_roles.py) — role response mapping and empty query. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects/projects.py) | [tests/backend/services/projects/test_projects.py](../tests/backend/services/projects/test_projects.py) — missing creator-role rollback and empty query. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | [tests/backend/services/security/test_session.py](../tests/backend/services/security/test_session.py) — revoke/refresh behavior and valid/unknown secret validation. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | [tests/backend/services/test_catalog/test_categories.py](../tests/backend/services/test_catalog/test_categories.py) — required-input validation and empty query. |
| [`app/backend/services/test_catalog/environment_shapes.py`](../app/backend/services/test_catalog/environment_shapes.py) | [tests/backend/services/test_catalog/test_environment_shapes.py](../tests/backend/services/test_catalog/test_environment_shapes.py) — valid contract creation and invalid additional-property policy. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | [tests/backend/services/test_catalog/test_statuses.py](../tests/backend/services/test_catalog/test_statuses.py) — duplicate status-name handling and missing status-set rejection. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | [tests/backend/services/test_catalog/test_test_cases.py](../tests/backend/services/test_catalog/test_test_cases.py) — create orchestration/reference checks and empty query. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | [tests/backend/services/test_catalog/test_test_suites.py](../tests/backend/services/test_catalog/test_test_suites.py) — missing-project rejection and empty query. |
| [`app/backend/services/test_execution/__init__.py`](../app/backend/services/test_execution/__init__.py) | No standalone tests; the package initializer contains no service behavior. |
| [`app/backend/services/test_execution/executions.py`](../app/backend/services/test_execution/executions.py) | [tests/backend/services/test_execution/test_executions.py](../tests/backend/services/test_execution/test_executions.py) — inaccessible execution produces an empty result. |
| [`app/backend/services/test_execution/runs.py`](../app/backend/services/test_execution/runs.py) | [tests/backend/services/test_execution/test_runs.py](../tests/backend/services/test_execution/test_runs.py) — rejects inaccessible test-case versions and handles empty queries. |

### Step 7: project permission collaborator rebuild (applied)

Replaced the inherited `ProjectPermissionOperations` mixin with
[`ProjectPermissionQueries`](../app/backend/services/utils/project_permissions.py),
a composed collaborator exposing `projects_with_permission` and
`require_projects`. These methods retain the membership → role → role
permission → permission lookup and project denial behavior.

Moved catalog visibility and suite-write query construction to the
module-level functions in
[`visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py).
Project, catalog, and execution services now compose the permission
collaborator or pass it to the relevant visibility query instead of inheriting
intermediate methods. API exception imports point to the new permission
module. The service-surface results above reflect the resulting composition;
the remaining service-local helper methods were subsequently removed in
Step 8.

Updated permission-query tests are in
[`test_project_permissions.py`](../tests/backend/services/utils/test_project_permissions.py);
catalog visibility query behavior is covered in
[`test_visibility_queries.py`](../tests/backend/services/test_catalog/test_visibility_queries.py).

### Step 8: service helper inlining (applied)

Rechecked every service class against Step 3 and removed the remaining
intermediate methods. All methods whose names began with `_` were deleted;
their logic is repeated directly in each operation that needed it. Public
methods with the same intermediate role were treated the same way, including
validation, query construction, response mapping, version-history checks,
execution locking/revision creation, and run setup-data construction.
`UserService.create_in_transaction` was removed and its transactional user
creation logic now lives in first-admin bootstrap.

Current Step 3 result: **PASS for every concrete service class.** The shared
permission collaborator's two explicit query operations remain outside
concrete service classes; module-level query functions and the audit recorder
are not service methods. Step 2 results are recorded above.

Automated tests were not run or modified for this step, per the repository's
test instructions. Existing test modules still reference the removed helpers:
[`test_user_group_members.py`](../tests/backend/services/identity/test_user_group_members.py),
[`test_test_cases.py`](../tests/backend/services/test_catalog/test_test_cases.py),
and [`test_runs.py`](../tests/backend/services/test_execution/test_runs.py).
Those tests need to be updated separately before they can validate the new
service surfaces.

Run the suite from the repository root with:

```sh
.venv/bin/python -m unittest discover -v
```
