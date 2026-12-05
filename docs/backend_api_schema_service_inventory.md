# Backend API, schema, and service review inventory

This file tracks review progress. Each file is a row, and each review step is
a column. Step 1 covers API authorization gates. Step 2 is the Pydantic
input/output review, currently paused as pending. Step 3 reviews service
classes for public helper/intermediate methods.

## Review steps

| Step | Scope |
|---|---|
| 1 | Review each API file for a permission dependency, allowing intentional self-service/session endpoints. |
| 2 | **Pending.** Review service inputs and outputs for Pydantic models; paused to continue other review steps. |
| 3 | Review service classes for public helper/intermediate methods and underscore-prefixed methods; record exact pass/fail evidence. |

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
| [`app/backend/api/v1/test_catalog/test_cases.py`](../app/backend/api/v1/test_catalog/test_cases.py) | **Pass.** Query requires `TEST_CATALOG_READ`; create/fork/update/rollback/delete require `TEST_CATALOG_WRITE`. Mutations handle project-level denials. |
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

| File (repository path) | Step 1: API permission-gate review |
|---|---|
| [`app/backend/schemas/common.py`](../app/backend/schemas/common.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/identity/authentication.py`](../app/backend/schemas/identity/authentication.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/identity/platform_authorization.py`](../app/backend/schemas/identity/platform_authorization.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/identity/user.py`](../app/backend/schemas/identity/user.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/identity/user_group_members.py`](../app/backend/schemas/identity/user_group_members.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/identity/user_groups.py`](../app/backend/schemas/identity/user_groups.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/projects/clients.py`](../app/backend/schemas/projects/clients.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/projects/project_members.py`](../app/backend/schemas/projects/project_members.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/projects/project_roles.py`](../app/backend/schemas/projects/project_roles.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/projects/projects.py`](../app/backend/schemas/projects/projects.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/security/session.py`](../app/backend/schemas/security/session.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/categories.py`](../app/backend/schemas/test_catalog/categories.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/environment_shapes.py`](../app/backend/schemas/test_catalog/environment_shapes.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/status_sets.py`](../app/backend/schemas/test_catalog/status_sets.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/statuses.py`](../app/backend/schemas/test_catalog/statuses.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/test_case_versions.py`](../app/backend/schemas/test_catalog/test_case_versions.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/test_cases.py`](../app/backend/schemas/test_catalog/test_cases.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_catalog/test_suites.py`](../app/backend/schemas/test_catalog/test_suites.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_execution/__init__.py`](../app/backend/schemas/test_execution/__init__.py) | Not applicable; schema review pending. |
| [`app/backend/schemas/test_execution/runs.py`](../app/backend/schemas/test_execution/runs.py) | Not applicable; schema review pending. |

## Service files (22)

| File (repository path) | Step 1: API permission-gate review | Step 2: Pydantic input/output review | Step 3: service-method surface review |
|---|---|---|---|
| [`app/backend/services/utils/project_permissions.py`](../app/backend/services/utils/project_permissions.py) | Not applicable; shared collaborator, not an API router. | **[pending]** | **N/A.** `ProjectPermissionQueries` exposes only the two explicit shared operations `projects_with_permission` and `require_projects`. Service classes compose it rather than inheriting its methods. |
| [`app/backend/services/test_catalog/visibility_queries.py`](../app/backend/services/test_catalog/visibility_queries.py) | Not applicable; module-level query functions, not an API router or service class. | **[pending]** | **N/A.** Catalog visibility and suite-write query functions are module-level; they do not add helper methods to service instances. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Not applicable; service file. | **[pending]** | **PASS.** `activate_user` and `deactivate_user` are account operations; constructor only assigns `self.db`. No helper methods remain on the service surface. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Not applicable; service file. | **[pending]** | **PASS.** `login` is the service operation; constructor only assigns `self.db`. Persistence and transaction operations call `self.db` directly. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | Not applicable; helper file. | **[pending]** | **N/A (module function).** `record_platform_admin_audit` is a module-level helper, not a method exposed by a service class. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Not applicable; service file. | **[pending]** | **PASS.** `has_permission` and `permissions_for_user` are service operations; constructor only assigns `self.db`. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Not applicable; service file. | **[pending]** | **FAIL.** `create_in_transaction` is a public intermediate helper used by first-admin bootstrap rather than an API-facing user operation. Other methods (`search_by_email_prefix`, `query`, `create`, `update`, `update_password`) are service operations. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Not applicable; service file. | **[pending]** | **FAIL.** `_group_snapshots` and `_record_group_changes` are underscore-prefixed helpers callable as normal Python methods; both are used internally by membership operations. `query`, `assign`, `remove`, and `replace_user_groups` are the service operations. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Not applicable; service file. | **[pending]** | **PASS.** `query` is the service operation; constructor only assigns `self.db`. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Not applicable; service file. | **[pending]** | **PASS.** `query`, `create`, and `update` are its service operations; project authorization is composed through `ProjectPermissionQueries`, not inherited as service methods. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Not applicable; service file. | **[pending]** | **PASS.** `query`, `assign_users`, and `replace_user_roles` are its service operations; project authorization is composed through `ProjectPermissionQueries`. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/project_roles.py) | Not applicable; service file. | **[pending]** | **PASS.** `query` is the service operation; no helper methods or inherited operations remain. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects.py) | Not applicable; service file. | **[pending]** | **PASS.** `query`, `query_users`, and `create` are its service operations; project authorization is composed through `ProjectPermissionQueries`. |
| [`app/backend/services/security/session.py`](../app/backend/services/security/session.py) | Not applicable; service file. | **[pending]** | **PASS.** `revoke` and `validate` are the session operations; `SessionValidationResult` is a data type, not a helper method. |
| [`app/backend/services/test_catalog/categories.py`](../app/backend/services/test_catalog/categories.py) | Not applicable; service file. | **[pending]** | **PASS.** `create_many`, `query`, and `delete` are its service operations; visibility and permission operations are called from separate modules/collaborators. |
| [`app/backend/services/test_catalog/environment_shapes.py`](../app/backend/services/test_catalog/environment_shapes.py) | Not applicable; service file. | **[pending]** | **FAIL.** Public static method `validate_contract` is an intermediate validation helper called by `create` and `update`. |
| [`app/backend/services/test_catalog/statuses.py`](../app/backend/services/test_catalog/statuses.py) | Not applicable; service file. | **[pending]** | **PASS.** `query`, `create`, and `populate` are the service operations; no helper methods or inherited operations remain. |
| [`app/backend/services/test_catalog/test_cases.py`](../app/backend/services/test_catalog/test_cases.py) | Not applicable; service file. | **[pending]** | **FAIL.** Public intermediate helpers: `get_visible_case`, `get_visible_category`, `case_response`, `require_status_set`, `require_environment_shape`, `get_tip`, `ordered_history`, `versions_have_executions`, `case_has_executions`, `versions_have_forks`, `requested_reference`, `version_response`, and `ordered_responses`. They remain directly callable on the service instance. |
| [`app/backend/services/test_catalog/test_suites.py`](../app/backend/services/test_catalog/test_suites.py) | Not applicable; service file. | **[pending]** | **FAIL.** Public intermediate helpers `apply_filters`, `summary_response`, `version_response`, and `ordered_responses` remain directly callable on the service instance. |
| [`app/backend/services/test_execution/__init__.py`](../app/backend/services/test_execution/__init__.py) | Not applicable; package initializer. | **[pending]** | **N/A.** No service class or methods. |
| [`app/backend/services/test_execution/executions.py`](../app/backend/services/test_execution/executions.py) | Not applicable; service file. | **[pending]** | **FAIL.** Public intermediate helpers `latest_revision`, `add_revision`, `lock_execution_for_write`, `version_response_with_statuses`, and `validate_environment` remain directly callable. |
| [`app/backend/services/test_execution/runs.py`](../app/backend/services/test_execution/runs.py) | Not applicable; service file. | **[pending]** | **FAIL.** `build_execution_data` is a public intermediate helper used by `create` and `populate`; it remains directly callable. |

### Step 2 status

**[pending]** The Pydantic input/output review is paused and will be resumed
later, as requested.

### Step 3 summary

**Current outcomes:** The `BaseOperations` wrappers and
`ProjectPermissionOperations` inheritance have both been removed.
`ProjectPermissionQueries` is composed by relevant services, while catalog
visibility functions are module-level. The remaining failures are the
service-local intermediate methods listed above. The audit recorder and
visibility query functions are module-level, and the test-execution package
initializer defines no methods, so these are not service-class failures.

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
| [`app/backend/services/utils/service.py`](../app/backend/services/utils/service.py) | Delete after all `BaseOperations` imports, inheritance, and wrapper calls have been removed. |
| [`app/backend/services/admin.py`](../app/backend/services/admin.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/identity/authentication.py`](../app/backend/services/identity/authentication.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.commit()` and `self.rollback()` with `self.db.commit()` and `self.db.rollback()`. |
| [`app/backend/services/identity/platform_admin_audit.py`](../app/backend/services/identity/platform_admin_audit.py) | No change: module-level helper receives and uses `db` directly; it does not inherit from `BaseOperations`. |
| [`app/backend/services/identity/platform_authorization.py`](../app/backend/services/identity/platform_authorization.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.add(user).commit()` with direct `self.db.add(user)` then `self.db.commit()`, and replace remaining `self.commit()`/`self.rollback()` calls with direct session calls. |
| [`app/backend/services/identity/user_group_members.py`](../app/backend/services/identity/user_group_members.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. Replace `self.add(...)`, `self.delete(...)`, and `self.commit()` with direct `self.db.add(...)`, `self.db.delete(...)`, and `self.db.commit()`. |
| [`app/backend/services/identity/user_groups.py`](../app/backend/services/identity/user_groups.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/projects/clients.py`](../app/backend/services/projects/clients.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. Replace `self.rollback()` with `self.db.rollback()` and `self.commit().refresh(client)` with sequential `self.db.commit()` and `self.db.refresh(client)`. |
| [`app/backend/services/projects/project_members.py`](../app/backend/services/projects/project_members.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. No wrapper calls to replace. |
| [`app/backend/services/projects/project_roles.py`](../app/backend/services/project_roles.py) | Remove `BaseOperations` inheritance/import; add a constructor assigning `self.db = db`. No wrapper calls to replace. |
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects.py) | Keep `ProjectPermissionOperations` inheritance; add a constructor assigning `self.db = db` without calling `super()`. Replace `self.rollback()` with `self.db.rollback()`. |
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
| [`app/backend/services/identity/user.py`](../app/backend/services/identity/user.py) | Cover email-prefix search and query filtering/pagination; create and update response/persistence; password updates storing a hash rather than plaintext; validation/conflict errors; and `create_in_transaction` leaving commit responsibility to its caller. |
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
| [`app/backend/services/projects/projects.py`](../app/backend/services/projects.py) | [tests/backend/services/projects/test_projects.py](../tests/backend/services/projects/test_projects.py) — missing creator-role rollback and empty query. |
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
service-local helper methods remain separately identified as failures.

Updated permission-query tests are in
[`test_project_permissions.py`](../tests/backend/services/utils/test_project_permissions.py);
catalog visibility query behavior is covered in
[`test_visibility_queries.py`](../tests/backend/services/test_catalog/test_visibility_queries.py).

Run the suite from the repository root with:

```sh
.venv/bin/python -m unittest discover -v
```
