# Identity architecture

This document describes user accounts and platform identity administration.
Authentication and authorization rules are documented in
[Security architecture](./architecture_security.md).

## User accounts

Users authenticate with email and password. Self-registration creates an
inactive account, which cannot authenticate until activated. An admin
can activate an account through the permission-gated admin API and Admin UI.
A deactivation service method exists but is
intentionally dormant: no API exposes it. If invoked by trusted backend code,
it revokes the user's sessions and records an audit event.

The identity API supports user registration and administration, user-group
queries, and group membership assignment/removal. Permission-catalog and
group-permission editing endpoints are not part of the MVP API. The
permission-gated group query includes a read-only summary of each group's
granted platform permissions for the access-administration wizard.

`GET /users/me` validates the current HTTP-only session and returns the
authenticated user's profile and effective platform permission codes. The
endpoint reuses session verification and does not require the separate
`USER_READ` platform permission.

Entity queries use `POST /users/query`, `POST /groups/query`, and
`POST /group-memberships/query`, each accepting a JSON list of filter
objects. Successful API responses use list payloads.
Group membership assignment and removal each accept a list of actions and
are handled by one service operation. `PUT /group-memberships` replaces one
user's complete group set atomically and is used by the Admin UI.

## Platform groups

Platform groups provide a way to assign platform permissions to users through
group membership. Group membership is distinct from project membership and
does not grant project-scoped permissions.

The platform group catalog and permission grants are seeded during startup.
The predefined groups are:

| Group | Platform permissions |
|---|---|
| `super` | All defined platform permissions; reserved for bootstrap and recovery administration. |
| `platform_user_admin` | `USER_ACTIVATE`, `USER_READ` |
| `platform_access_admin` | `USER_READ`, `USER_GROUP_READ`, `USER_GROUP_MEMBERS_READ`, `USER_GROUP_MEMBERS_WRITE` |
| `client_project_admin` | `CLIENT_PROJECT_READ`, `CLIENT_WRITE`, `PROJECT_WRITE` |
| `project_member_admin` | `CLIENT_PROJECT_READ`, `USER_READ`, `PROJECT_MEMBERS_READ`, `PROJECT_MEMBERS_WRITE` |
| `test_catalog_reader` | `CLIENT_PROJECT_READ`, `TEST_CATALOG_READ` |
| `test_catalog_editor` | `CLIENT_PROJECT_READ`, `TEST_CATALOG_READ`, `TEST_CATALOG_WRITE` |
| `test_execution_reader` | `CLIENT_PROJECT_READ`, `TEST_EXECUTION_READ` |
| `test_executor` | `CLIENT_PROJECT_READ`, `TEST_EXECUTION_READ`, `TEST_EXECUTION_WRITE` |
| `test_run_coordinator` | `CLIENT_PROJECT_READ`, `TEST_CATALOG_READ`, `TEST_EXECUTION_READ`, `TEST_EXECUTION_SETUP_WRITE` |

These are platform API gates only; they do not grant project membership or
project-scoped permissions. Group grants are synchronized from code during
startup. The groups are not automatically assigned to ordinary users.
`test_catalog_editor` includes access to shared catalog content, which has no
project-membership scope.
`platform_user_admin` is for account inspection and activation.
`platform_access_admin` is for inspecting and assigning platform groups;
`USER_GROUP_MEMBERS_WRITE` is a high-trust capability. Changes to `super`
membership additionally require the actor to already belong to `super`, and
the last active super administrator cannot be removed.

For the MVP, predefined platform groups and their permission grants are
controlled by code and startup bootstrap. Ordinary users do not create or
edit groups or change group-permission assignments. Group reads may be
exposed, and group membership assignment/removal remains a separate supported
operation subject to its platform permission. Permission-catalog reads are
not part of the MVP user-facing API; authorization checks still use the permission
catalog internally.

`GET /users/me` includes the authenticated user's effective platform
permission codes as `platform_permissions`. The frontend may use these for
navigation visibility only; protected backend routes continue to verify
permissions on every request.

Group assignment is performed by a transactional full-replacement operation
for the selected user, with actor and before/after state recorded in
`platform_admin_audits`. Account activation records the acting administrator
and activation state in the same audit table. The user-admin UI and one-time
first-human-admin CLI are documented in
[Platform administration design](./platform_administration_design.md).

The prior user-group creation/update routes have been removed. The previous
create operation derived the creator from authentication and committed the
group with its initial membership atomically; group catalogs are now
controlled by bootstrap and code.

## Source locations

- [Identity models](../app/database/model/identity)
- [Identity API](../app/backend/api/v1/identity)
- [Identity services](../app/backend/services/identity)
- [Permission definitions](../app/backend/library/permissions_library.py)
