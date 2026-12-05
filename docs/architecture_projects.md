# Projects architecture

This document describes clients, projects, project membership, roles, and
project-scoped access. The general permission model is documented in
[Security architecture](./architecture_security.md).

## Clients and projects

Clients contain projects. A project can have members, each associated with a
project role; roles are assigned project permissions. The data model is in
`app/database/model/projects`.

Client and project reads share the platform `CLIENT_PROJECT_READ` gate.
Visibility is independently scoped by the caller's project membership and
`PROJECT_READ_SCOPED` permission for at least one relevant project. A caller
can see a client only when at least one of its projects is readable to them,
and can see only projects they are permitted to read.
Reads use `POST /clients/query` and `POST /projects/query`, each accepting a
JSON list of filter objects.

Client writes use `CLIENT_WRITE`; standalone project creation uses
`PROJECT_WRITE`. The creator is assigned the seeded `creator` role in a new
project.

Updating a client uses `PUT /clients/{client_id}` with `{ "id": client_id,
"name": updated_name }`. The path and body IDs must match. The operation
requires platform `CLIENT_WRITE` and returns a one-element list containing the
updated client.

Creating a client always creates its first project and adds the caller as
that project's first member with the seeded `creator` role, which has the
scoped owner capabilities. The request may supply the initial project name;
otherwise it is named `<client name>_workspace`. Client, project, and
membership creation happen in one transaction. This bootstrap operation
requires platform `CLIENT_WRITE` only: creating the initial project and
assigning its owner membership are part of creating a valid client, not
separate project/member API operations. It does not require platform
`PROJECT_WRITE` or `PROJECT_MEMBERS_WRITE` gates or a scoped member-write
permission for this initial assignment. Later project creation and member
assignment require their normal platform and project-scoped permissions.
`ClientService` owns the complete bootstrap transaction: it creates the
client, workspace project, and creator membership without calling
`ProjectService` or splitting the operation across service boundaries.

The bootstrap role grants project-scoped read access, but does not grant the
platform `CLIENT_PROJECT_READ` permission. A caller with that platform
permission can query the new project and client, subject to the scoped
`PROJECT_READ_SCOPED` check. Creating the client does not implicitly grant
the platform read permission.

## Project membership

Adding project members uses `POST /project-memberships`. Each assignment
specifies a project, user, and project role. The caller must have platform
`PROJECT_MEMBERS_WRITE` permission and `PROJECT_MEMBER_WRITE_SCOPED` in
every project included in the request.

Project member reads use `POST /project-memberships/query`, with a JSON list
of filter objects. They require platform `PROJECT_MEMBERS_READ` and
return memberships only in projects where the caller has
`PROJECT_MEMBER_READ_SCOPED`. This scoped permission authorizes disclosure
of that project's users and role assignments. The response includes each
member's name and email and the assigned role name, so clients can render the
roster without separate user or role lookups.

The read-only `POST /project-roles/query` endpoint uses the same platform
`PROJECT_MEMBERS_READ` gate and returns the predefined project roles for
member assignment. It is needed to populate role choices when assigning a
member, not to display the existing membership roster.

`PUT /project-memberships/roles` replaces one user's assigned roles within a
project. The request contains `project_id`, `user_id`, and the complete
desired `role_ids` list; an empty list removes all of that user's roles in
the project. The operation requires platform `PROJECT_MEMBERS_WRITE` and
`PROJECT_MEMBER_WRITE_SCOPED` for the project, validates referenced records,
and applies additions/removals in one transaction.

The authenticated `GET /users/search?email_prefix=...` endpoint returns
active accounts whose email starts with the supplied prefix. It requires
`USER_READ` and supports the standard `offset` and `limit` pagination
parameters (maximum page size 500).

Bulk assignment checks existing rows by exact `(project_id, user_id, role_id)`
tuples rather than by independent `IN` lists, so unrelated combinations are
not fetched and mistaken for requested assignments.

`POST /project-users/query` returns distinct users in projects the caller can
read with `PROJECT_MEMBER_READ_SCOPED`. Project IDs may be supplied in the
query objects; inaccessible and nonexistent projects produce no results.

Project member assignment remains implemented. Role administration and
project-permission administration are not user-facing MVP operations.

For the MVP, project roles and their permission grants are predefined in code
and applied by startup bootstrap. Users do not create or edit roles or manage
role-permission assignments through the API. The unused role-permission
assignment and project-permission CRUD services have been removed. A
read-only project-role query service remains available internally.

The seeded project roles are:

| Role | Project-scoped capabilities |
|---|---|
| `creator` | Full project access; assigned to a project's creator. |
| `admin` | Full project access, including project and member administration. |
| `member_manager` | Read project details and manage its members and their roles. |
| `test_designer` | Read project details and read or edit its test catalog. |
| `test_lead` | Read the catalog and executions, set up runs, and operate executions. |
| `tester` | Read the catalog and executions, and update executions. |
| `auditor` | Read project details, the test catalog, and executions. |

These roles grant only project-scoped permissions. A matching platform
permission is still required to enter the corresponding API operation, and
platform permissions do not grant project membership or project-scoped access.
Startup bootstrap synchronizes descriptions and permission assignments for
these predefined roles with their code definitions.

## Source locations

- [Project models](../app/database/model/projects)
- [Project API](../app/backend/api/v1/projects)
- [Project services](../app/backend/services/projects)
- [Permission definitions](../app/backend/library/permissions_library.py)
