# Security architecture

This document describes authentication, sessions, and the cross-cutting
authorization model. Domain documents specify the permissions required for
their operations.

## Authentication and sessions

Successful login creates a server-side session and returns its secret in an
HTTP-only `session_secret` cookie. The database stores a hash of the secret.
Session validation is implemented in
[`session.py`](../app/backend/services/security/session.py).
The current-session and logout operations each act on the single session
identified by the request cookie. The API does not expose a session-list or
revoke-all-sessions operation. Validation rejects expired or ended sessions
and sessions belonging to inactive accounts. The dormant backend
deactivation operation ends the account's existing sessions.

Self-registered accounts are inactive until activated; see
[Identity architecture](./architecture_identity.md) for account lifecycle
and platform identity administration.

## Authorization layers

Platform and project permissions are complementary checks:

- **Platform permission:** the route-level gate. Without it, the caller
  cannot enter that operation.
- **Project permission:** scopes access to a particular project and its
  confidential data. Passing the platform gate does not bypass this scope.
- **Membership and role:** project-scoped permissions are granted through
  the caller's membership role in the target project.

Where both platform and project permissions apply, the caller must pass
both. Checking a resource-specific project permission already verifies
access to that project; `PROJECT_READ_SCOPED` is not additionally required
unless the operation concerns basic project information. Platform
permissions remain separate route-level gates.

Permission catalogs, definitions, and seed grants are bootstrapped at
startup. The seeded `super` platform group has broad platform permissions.
Other predefined platform groups separate account administration from
platform-group administration. `USER_GROUP_MEMBERS_WRITE` permits managing
ordinary group memberships, but changing `super` membership additionally
requires the actor to already belong to `super`. The backend prevents removal
of the last active super administrator and records membership changes in the
platform-admin audit log.
Project roles are defined separately in
[Projects architecture](./architecture_projects.md), with full-access
`creator` and `admin` roles and more limited catalog, execution, audit, and
member-management roles.

For the MVP, permission definitions and grants are not user-managed. Runtime
authorization continues to use the bootstrapped data, but user-facing
raw permission-catalog reads and group-permission editing operations are not
part of the MVP API. The permission-gated group query exposes read-only
summaries of each predefined group's grants for platform access
administration. This does not alter the API-gate or project-scoped checks
described above.

## Scoped visibility

`PROJECT_READ_SCOPED` grants visibility to basic project information. It
does not grant visibility to every resource scoped to that project. Each
domain uses its own project permission, such as catalog-read or
execution-read scope. A caller must be a member of the relevant project and
have the scoped permission appropriate to the requested resource.

For domain-specific access rules, see:

- [Projects architecture](./architecture_projects.md)
- [Test catalog architecture](./architecture_test_catalog.md)
- [Test execution architecture](./architecture_test_execution.md)

## Source locations

- [Authentication API](../app/backend/api/v1/identity/authentication.py)
- [Platform authorization API](../app/backend/api/v1/identity/platform_authorization.py)
- [Session service](../app/backend/services/security/session.py)
- [Permission definitions](../app/backend/library/permissions_library.py)
- [Project permission checks](../app/backend/services/utils/project_permission_operations.py)
