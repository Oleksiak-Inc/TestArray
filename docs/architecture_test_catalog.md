# Test catalog architecture

This document describes test suites, categories, cases, versions, and catalog
visibility. Cross-cutting authorization rules are documented in
[Security architecture](./architecture_security.md). Run setup and the use of
catalog versions by executions are documented in
[Test execution architecture](./architecture_test_execution.md).

## Ownership model

```text
Project (optional)
  └── TestSuite
        └── Category
              └── TestCase
                    └── TestCaseVersion
                          └── Execution
```

- A suite has an optional `project_id`. A null value means the suite is
  shared; otherwise the project owns the suite and all its categories, cases,
  and versions.
- A category belongs to one suite. Names are unique within that suite, and a
  category may be empty.
- A case belongs to one category and therefore to exactly one suite. There
  is no case-to-suite junction and no project ID on a case.
- A case can be referenced by executions in many runs/projects. Repeated
  execution does not make the case shared between suites.
- Versions retain the content, status-set and optional environment-shape
  contract selected by an execution. Category is case classification, not
  version content.
- A copied case starts its own version chain. Its initial version may have
  `copied_from_version_id` pointing to the exact source version. This is
  provenance only; `parent_version_id` continues to mean the previous
  version of the same case.

## Visibility and permissions

Catalog routes require platform `TEST_CATALOG_READ` or
`TEST_CATALOG_WRITE`. Project membership/role permissions apply at the suite
boundary:

- Shared suites and their entire catalog trees are visible to callers who
  pass the platform catalog-read gate.
- A project-owned suite and its entire tree are visible only to a member who
  has `TEST_CATALOG_READ_SCOPED` in that project.
- Writes to a project-owned suite or descendant require
  `TEST_CATALOG_WRITE_SCOPED` in the owning project. Shared content needs no
  project-scoped grant, but still requires the platform write permission.
- `PROJECT_READ_SCOPED` alone does not grant catalog access.
- The caller either has access to a suite's catalog tree or does not. A
  permission check never filters some cases out of a suite that the caller
  can otherwise see. Query filters may still request a subset of visible
  suites or cases.
- Inactive suites are omitted from normal suite/category/case/version
  queries. Their records remain for historical references. Execution
  visibility and the associated test-case-version snapshot follow execution
  permissions instead: a caller with `TEST_EXECUTION_READ` and the
  appropriate project-scoped execution-read permission can read the complete
  test-case content attached to an accessible execution without also having
  `TEST_CATALOG_READ` or `TEST_CATALOG_READ_SCOPED`. This is intentional:
  the version content is necessary to understand and perform that execution,
  while the caller still cannot browse the wider catalog without catalog
  permissions.

`ProjectPermissionQueries` provides project-scoped permission queries and
checks. The catalog's `visibility_queries.py` module builds visible-suite,
visible-category, visible-case, and visible-version queries for catalog
operations. Execution reads use the run's project-scoped execution-read
permission and may include the exact linked version snapshot independently
of catalog browsing permissions. Mutations independently recheck their
required visibility and write scope; a prior query result is not
authorization for a later operation.

## Catalog workflows

- **Suites:** `POST /test-suites` creates an empty suite with a name and
  optional project owner. Project ownership must exist and the caller must
  have catalog-write scope in it. `POST /test-suites/query` returns visible
  suites, including empty suites, their categories, and their cases with
  tip versions and full ordered histories. Suite names are not unique;
  IDs identify suites. Deleting a suite is soft (`active=false`) and
  requires its owning suite's write permission.
- **Categories:** `POST /categories` creates a category under a visible,
  writable suite. `POST /categories/query` returns all visible categories,
  including unused categories; filters may include category ID/name and
  suite ID/name. `DELETE /categories/{category_id}` is allowed only when
  the category contains no cases. This lifecycle allows categories to be
  created and selected before any case exists.
- **Cases:** `POST /test-cases` accepts a non-empty list of
  `TestCaseCreateRequest` objects. Each case is created under an existing
  visible, writable category with its initial version. The list is processed
  in one service/database transaction: if any item fails validation or
  authorization, none of the cases in that request are committed. The
  endpoint has no backend list-size cap; clients may submit smaller lists to
  manage resource usage. Responses contain the created cases in request
  order. Case names are trimmed and cannot be empty or whitespace-only. Case
  queries return the owning suite, category, tip and full ordered version
  history. Cases are not linkable to multiple suites.
- **Case category/suite changes:** a case can change category (and thereby
  suite) only while none of its versions has an execution. Both source and
  destination suite write permissions are required. Once used, changing
  category or suite requires a separate case, normally created by copying a
  chosen version.
- **Forks:** `POST /test-cases/fork` copies one visible source version into a
  new case under a visible, writable destination category. The new root
  version stores `copied_from_version_id` and has no same-case history
  parent. It is an independent snapshot; later source edits do not cascade.
  A source version referenced by a fork cannot be deleted.
- **Case deletion:** a case can be deleted only when it has no executions and
  none of its versions is referenced as fork provenance. Versions are
  deleted with the eligible case. Execution-referenced cases and history are
  retained.

### Draft editing and version history

A case is a draft until any execution references any of its versions:

- Draft version content may be edited in place. The update requires the
  current tip ID and does not create another version.
- A draft's category may be changed, including moving the case to another
  suite, subject to write permission for both suites.
- The service checks executions across the entire case history while holding
  the case row lock. Execution creation also locks the case before it creates
  executions, so an edit cannot race the transition from draft to used.

After the first execution references any version:

- In-place edits are rejected. Editing the current tip appends a child
  version, copying fields not included in the request.
- Category and suite ownership cannot change. Create a separate case from a
  selected source version to change classification or ownership.
- Executions keep their exact version IDs. Existing versions are not edited
  in place.

Each case has one linear version chain. Rollback removes later versions only
when none is used by an execution or referenced by a fork; otherwise it
appends a copy of the requested historical content after the current tip.
Explicit version deletion is limited to an unused current tip, and a case
must retain one version. A version used by an execution or referenced by a
fork cannot be deleted.

## Query and response contract

`POST /test-suites/query`, `/categories/query`, and `/test-cases/query`
accept lists of filter objects, with pagination in query parameters. The
authenticated user ID is injected by the API and cannot be selected by the
caller. Query objects are OR alternatives; fields within each object are
ANDed. Empty query lists return `[]`; an empty filter object matches the
paginated visible collection. Results have stable ID ordering and are
deduplicated.

Test-case text filters (`project_name`, `test_suite_name`, `category_name`,
`status_set_name`, `version_name`, `description`, `steps`, and
`expected_result`) use case-insensitive partial matching. IDs use exact
matching. Suite/category filters match ownership-tree values. Suite query
filters select suites but return their complete visible categories and cases.
There is no standalone test-case GET API.

Status sets are global reusable catalog data referenced by versions. Each
status belongs to exactly one status set; the same status record cannot be
linked into another set or left unassigned. Status names need only be unique
within their own set, so different sets may contain statuses with the same
name. Status and status-set names are trimmed and cannot be blank. There are
no status relink or unlink operations. Case creation and version edits
validate the selected status set, and an execution's selected
status must belong to the status set referenced by its version. Creating a
status set or populating it deduplicates duplicate names in the submitted
payload, keeping the first occurrence; when populating an existing set, the
operation rejects names already in that set.
The migration making `status_set_id` required stops with an explicit error if
legacy unassigned status rows remain; it does not guess an owning set or
discard those rows.

Suite reads include each case's complete ordered version history. This lets
suite detail and run setup select an exact version from one consistent
response. The service loads histories in a batched query rather than issuing
one request per case; response size grows with the number of cases and their
histories, so revisit this contract only if measured payload or latency becomes
a problem. Run creation currently pages through all visible suites and their
histories, then filters to the selected project in the browser. This avoids
per-case requests but also transfers unrelated suites. Keep the single
expanded response contract for now; if this becomes costly, scope the same
query to the selected project's suites plus shared suites rather than adding a
separate light/heavy API.

Each status may store nullable `background_color` and `detail_color` values as
`#RRGGBB` hex strings. The detail color is used for both status text and its
border. Null colors render as a white background with black text and border.

## Environment shapes

Environment shapes are test-catalog data referenced by versions. They are
not project-owned: reading requires `TEST_CATALOG_READ`; creating, editing,
or deleting an unused shape requires `TEST_CATALOG_WRITE`. A referenced
shape is immutable and cannot be deleted. Changing the contract requires a
new shape and a new version referencing it.

Shapes are JSON Schema Draft 2020-12 object schemas with `x-mutability`
(`immutable` or `mutable`) on each top-level property. Additional properties
are rejected at every object level; `format` is annotation-only. Each
execution stores its own JSONB environment snapshot, validated against the
selected version's shape during creation/update. A default shape is bootstrapped
with required string fields `CPU`, `GPU`, `RAM`, `Chipset`, and `Resolution`,
and optional string fields `Keyboard_Layout`, `Control_Input`, and `Build`.

## Source locations

- [Test catalog models](../app/database/model/test_catalog)
- [Test catalog API](../app/backend/api/v1/test_catalog)
- [Test catalog services](../app/backend/services/test_catalog)
