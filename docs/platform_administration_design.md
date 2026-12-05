# Platform administration design

This document records the design and implementation of the first version of
platform administration: current-user permission discovery, account
activation, platform group assignment, and one-time first-human-admin setup.
It is not an implementation specification for user-managed permission
definitions. Platform groups and their permission grants remain defined in
code.

## Goals and non-goals

### Goals

- Let the frontend discover the signed-in user's effective platform
  permissions so it can show the appropriate administration navigation.
- Provide a platform Admin area with a user list, account activation, and a
  user-specific wizard to assign platform groups.
- Keep authorization enforcement on the backend for every protected
  operation; frontend visibility is only a usability feature.
- Provide a controlled, one-time way to create the first active human
  administrator without exposing a bootstrap endpoint in the API.
- Keep platform group assignment understandable as a high-trust
  administrative capability.

### Non-goals

- Editing permission definitions or the permissions granted by a group.
- Replacing project roles or project-scoped authorization.
- Making the Admin landing page itself a permissions editor.
- Removing the existing inactive system account or requiring the human
  bootstrap administrator to share its identity.

## Existing authorization model and relevant APIs

Platform group membership grants platform permissions. These are global API
gates and are independent of project membership and project-scoped role
permissions. For project-owned data, a platform grant does not bypass the
project membership and scoped-permission checks.

Relevant endpoints and gates:

| Endpoint | Current gate | Current behavior |
|---|---|---|
| `GET /users/me` | Valid session | Returns the signed-in user's profile and effective `platform_permissions`; does not require `USER_READ`. |
| `POST /users/query` | `USER_READ` | Queries users with filter objects and pagination. |
| `POST /users` | `USER_WRITE` | Creates a user through the standard user service. |
| `POST /admin/activate` | `USER_ACTIVATE` | Activates the account identified by email. |
| `POST /groups/query` | `USER_GROUP_READ` | Lists predefined platform groups. |
| `POST /group-memberships/query` | `USER_GROUP_MEMBERS_READ` | Lists users' group memberships. |
| `POST /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Adds user-to-group memberships. |
| `DELETE /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Removes user-to-group memberships. |
| `PUT /group-memberships` | `USER_GROUP_MEMBERS_WRITE` | Atomically replaces one user's complete group set and records before/after state. |

`PlatformAuthorizationService` currently checks one permission at a time by
joining the user's group memberships to group-permission assignments. There is
also a current-user query returning distinct effective permission codes for
`GET /users/me`.

The project-member UI already implements the two-list selector with `>`,
`<`, `>>`, and `<<` controls. The platform group wizard can reuse that
interaction pattern without changing the existing project-member workflow.

The `super` platform group currently grants every defined platform
permission. The seeded system identity belongs to `super`, but is inactive
and has no usable password. It cannot authenticate and is not the first
human administrator. The proposed human bootstrap flow creates a separate
active account.

## Current-user permissions for frontend navigation

### Implemented

Extend `GET /users/me` to include a `platform_permissions` field containing
the signed-in user's effective platform permission codes. Do not add a
separate permissions endpoint for this purpose.

Example response shape:

```json
{
  "id": 123,
  "first_name": "Ada",
  "last_name": "Lovelace",
  "email": "ada@example.test",
  "active": true,
  "created_at": "2026-01-01T12:00:00Z",
  "last_login_at": "2026-01-02T12:00:00Z",
  "platform_permissions": [
    "user.activate",
    "user.read",
    "user_group.read"
  ]
}
```

The permission list should be derived from the same group-membership and
group-permission data used by authorization checks. Return distinct
permission codes in stable order. Do not accept a user ID in this operation:
it reports only the authenticated caller's permissions. Do not include
project-scoped permissions in this field.

### Frontend use and backend enforcement

The frontend may use `platform_permissions` to decide whether to render the
Admin navigation and individual controls. If the permission request or
profile load fails, it should not reveal privileged navigation based on a
stale or assumed permission set.

This response is not an authorization token and must not be used by the
backend as proof of permission. Protected APIs continue to call the normal
backend permission checks on every request. For example:

- The Users view is gated by `USER_READ`.
- Activation is gated by `USER_ACTIVATE`.
- Group catalog and membership operations are gated by their corresponding
  group-read and group-membership permissions.

The backend must reject unauthorized requests even if the UI is bypassed,
manually navigated to, or supplied forged client state.

## Admin area and user workflows

### Admin landing page

The Admin page is an administrative hub, not a permission editor. Its
initial content is intentionally sparse, with a **Users** button as the
first available area. The Admin navigation is shown only when the
current user has at least one permission that grants access to an Admin
feature. Each feature and API is still independently protected.

Implemented route shape:

- `/admin` — Admin landing page.
- `/admin/users` — user list.
- `/admin/users/:userId/groups` — selected user's group-assignment wizard.

### Users list and activation

The Users view shows the full user list, with pagination. It can use the
existing `POST /users/query` route with `USER_READ`, filtering and paging as
needed.

For an inactive account, show an activate icon/action only when the signed-in
administrator has `USER_ACTIVATE`. Activating an account calls the existing
`POST /admin/activate` endpoint. The action should provide clear success and
error feedback and refresh the user's displayed status after success. Active
accounts do not show the activation action. No deactivation flow is included
in this design.

Selecting a user opens a group-assignment wizard. This wizard edits only the
selected user's group memberships; it does not edit group permission grants.

### Group-assignment wizard

The wizard presents:

- Available seeded groups in one list.
- Groups currently assigned to the selected user in the other list.
- `>`, `<`, `>>`, and `<<` controls matching the project-member role selector.
- A read-only summary of the platform permission codes granted by each group.
- A clear save/cancel flow and an explicit indication that group grants are
  global platform capabilities, not project-specific access.

The group list and current assignments are loaded from authenticated,
permission-protected APIs. The wizard should make the currently selected
user explicit and avoid accidentally applying changes to the signed-in
administrator.

The wizard uses one atomic backend operation that replaces the selected user's full
group set over separate client-side add/remove requests. The server validates
the user and every group, computes the effective additions and removals, and
commits the change as one transaction. If the transaction fails, the
original membership set remains intact.

Existing add, remove, and query group-membership routes remain available to
other callers. The replacement endpoint accepts `user_id` and the complete
`group_ids` list.

## Group-administration trust model

### Enforced MVP policy

`USER_GROUP_MEMBERS_WRITE` is a high-trust administrative permission.
An actor with this permission may manage ordinary seeded group memberships.
Only a user who already belongs to `super` may add or remove `super`
membership. The check is enforced by the backend on add, remove, and full
replacement operations; frontend controls are not an authorization boundary.
The backend serializes changes to the `super` membership and rejects removal
of the last active super administrator.

### Consequences and safeguards

- A group administrator cannot grant `super` to themselves or another user
  unless they already belong to `super`.
- A super administrator may grant or remove `super` membership, but cannot
  remove the final active super administrator.
- All group membership changes are auditable: actor, target user,
  timestamp, and before/after group sets. This is a recommended operational
  safeguard, not a replacement for authorization.
- Group grants remain code-defined and synchronized at startup. The
  management UI never edits the permissions attached to a group.
- Group permission summaries are display information; backend checks remain
  authoritative.

### Separation of account and access administration

Keep account administration and access administration as distinct
capabilities:

- Account administrators can inspect users and activate accounts.
- Access administrators can inspect groups and group memberships, and assign
  ordinary groups. Only existing super administrators can change `super`
  membership.

The seeded `platform_user_admin` group has `USER_READ` and `USER_ACTIVATE`.
The seeded `platform_access_admin` group has `USER_READ`, `USER_GROUP_READ`,
`USER_GROUP_MEMBERS_READ`, and `USER_GROUP_MEMBERS_WRITE`. Backend route gates
and the additional super-membership rule remain authoritative regardless of
the frontend controls.

`USER_WRITE` remains a separate capability for creating accounts through the
existing API. The initial Admin UI described here does not require a
user-creation control; self-registration remains separate.

## First-human-admin bootstrap

### Requirements

- Bootstrap must be backend code, not an HTTP endpoint.
- It must use the normal account-creation validation and password-hashing
  flow, then activate the newly created human account and assign it to
  `super`.
- It must not reuse, activate, or replace the inactive system identity.
- It must require an additional one-time secret and guard against repeat
  execution.
- It must not print or persist the bootstrap secret in application logs.

### Implemented flow

The one-time CLI command is:

```text
python -m app.backend.bootstrap.first_admin
```

1. Generate a high-entropy bootstrap secret out of band (for example,
   `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`). Supply it
   to the backend process through a deployment secret or a restricted,
   untracked environment file. Do not provide a default secret.
2. Run the command from a trusted backend host. Prompt interactively for the
   secret and the new human account's details. Do not accept the secret or
   password as command-line arguments, where process listings or shell
   history could expose them.
3. Validate the secret using a constant-time comparison. Require explicit
   confirmation of the account email before making changes.
4. In one database transaction, create the user using the regular user
   validation and password-hashing logic, mark the account active, assign
   the seeded `super` group, and record a durable bootstrap-completed marker.
   If any step fails, roll back all changes.
5. Refuse execution if the durable marker already exists or a human account
   already has a `super` membership. The inactive, passwordless system
   identity is not a human bootstrap account and must not count as completion.
6. Remove or rotate the bootstrap secret after success. The durable marker,
   rather than secret deletion alone, is what makes setup one-time.

The command should fail explicitly if required configuration is missing, the
secret is invalid, the group is absent, or the database state indicates the
operation already happened. It must not log secrets or create a success-shaped
partial result.

The secret is an additional safeguard, not proof that the host is trusted.
Anyone with control of the backend process and its secret store has powerful
access already. The one-time CLI, explicit confirmation, transaction, and
database guard reduce accidental or unauthorized bootstrap.

## Audit and operational considerations

Audit events:

- Account activated: actor user ID, target user ID, timestamp, and operation
  result.
- Account deactivated by trusted backend code: actor user ID, target user ID,
  timestamp, and before/after active state; the operation revokes existing
  sessions. No deactivation API is currently exposed.
- Group membership replaced: actor user ID, target user ID, timestamp,
  before/after group IDs or names, and operation result.
- First-human-admin bootstrap: created user ID, timestamp, and completion
  marker. Never record the bootstrap secret or plaintext password.

Audit records are persisted to `platform_admin_audits` in the same database
transaction as each activation, group change, or bootstrap. Existing request
logging is not a substitute for this domain audit history.

The one-time CLI marker is stored in the singleton
`platform_admin_bootstrap_state` table. Concurrent attempts cannot both
complete because they must insert the same singleton row in their transaction.

## Implementation record

1. **Permission discovery:** `/users/me` includes sorted, distinct effective
   `platform_permissions` and remains available to any valid session without
   `USER_READ`.
2. **Access-management API:** `PUT /group-memberships` replaces a selected
   user's complete group set in one transaction. Group summaries are
   available through the permission-gated group query. The existing
   membership query/add/remove APIs remain permission-gated.
3. **Account workflow:** the Admin Users page uses the existing paginated
   user query; the activate action is shown for inactive users when the
   current user has `USER_ACTIVATE`, and the backend enforces that gate.
4. **Audit safeguards:** activation, group membership changes, and bootstrap
   are written to `platform_admin_audits` with actor/target and state changes
   in the same transaction. Changes to `super` membership are restricted to
   existing super administrators, and the final active super administrator
   cannot be removed.
5. **Admin frontend:** the Admin landing page links to Users; the user list
   includes activation and a per-user group wizard with the project-member
   two-list selector pattern. UI permissions affect visibility only.
6. **First-admin CLI:** `python -m app.backend.bootstrap.first_admin` uses a
   configured token, standard password hashing, explicit email confirmation,
   a single transaction, and a singleton completion marker. It creates a
   distinct active human account assigned to `super`.
7. **Operational documentation:** the token is configured only for the
   backend service in Compose. Remove it from the environment and restart
   after successful bootstrap.

## Decisions recorded

| Topic | Decision/status |
|---|---|
| Current-user effective platform permissions | Approved: include `platform_permissions` in `GET /users/me`; no separate endpoint. |
| Frontend permission use | Approved: use for navigation and control visibility only; backend always rechecks. |
| Admin page scope | Approved: Admin landing page with Users entry; user list, inactive-account activation action, selected-user group wizard. |
| Group-permission editing | Out of scope; group grants remain code-defined. |
| Group assignment authority | Updated safeguard: `USER_GROUP_MEMBERS_WRITE` manages ordinary groups; only an existing `super` member may change `super` membership, and the final active super administrator is protected. |
| Account vs access administration | Implemented split: `platform_user_admin` has `USER_READ` and `USER_ACTIVATE`; `platform_access_admin` has user/group/membership read and membership-write capabilities. |
| Existing system account | Clarified: inactive and passwordless; it is not the first human user and does not conflict with human bootstrap. |
| First human administrator | Approved direction: one-time backend CLI, secret validation, standard user flow, auto-activation, `super` assignment, durable one-time guard. |
| Durable audit | Implemented with `platform_admin_audits`; records actor, target, action and before/after state, never credentials. |
| Prevent removal of last active super administrator | Enforced: super membership changes require an existing super administrator, and the final active super administrator cannot be removed. |
| Bootstrap marker schema and recovery procedure | Implemented as a singleton database marker; after successful setup remove the token from the environment and restart the backend. |

## Related source locations

- [Identity architecture](./architecture_identity.md)
- [Security architecture](./architecture_security.md)
- [Platform permission definitions](../app/backend/library/permissions_library.py)
- [Platform group definitions](../app/backend/library/platform_groups_library.py)
- [Current-user API](../app/backend/api/v1/identity/user.py)
- [Platform authorization API](../app/backend/api/v1/identity/platform_authorization.py)
- [Group-membership API](../app/backend/api/v1/identity/user_group_members.py)
- [User activation API](../app/backend/api/admin/admin_ops.py)
- [User service](../app/backend/services/identity/user.py)
- [Platform authorization service](../app/backend/services/identity/platform_authorization.py)
- [Project-member role selector](../frontend/src/ProjectMembersPage.js)
