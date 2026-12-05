# Test catalog ownership refactor plan

> Historical implementation plan. The ownership model described here is now
> implemented; use [test catalog architecture](./architecture_test_catalog.md)
> and [frontend flow](./frontend/frontend_flow.md#test-catalog) as the current
> contract rather than treating this plan as a pending checklist.

## Purpose and scope

This plan replaces the current case-level project scope, globally reusable
categories, and many-to-many suite/case association with a single ownership
tree. The goal is to make catalog visibility and lifecycle rules follow the
same ownership boundary, and to make category selection possible before a
test case exists.

This is a proof-of-concept/MVP refactor. No production-data migration,
compatibility period, or preservation of the old sharing behavior is in
scope. The target schema and API contracts should be implemented directly.
Other refactor plans are intentionally not inputs to this plan.

## Target domain model

```text
Project (optional)
  └── TestSuite
        └── Category
              └── TestCase
                    └── TestCaseVersion
                          └── Execution

TestCaseVersion.copied_from_version_id ──> source TestCaseVersion (optional)
```

- A test suite has one optional `project_id`. A null project means the suite
  is shared. A non-null project owns the suite and all its descendants.
- A category belongs to exactly one suite. Category names are unique within
  that suite, not globally. Categories can exist without cases.
- A test case belongs to exactly one category. It has no project ID and no
  suite junction row; its project and suite are derived through its category.
- Category is case classification, not version content. It is not copied
  into each version and does not change as a version is edited.
- A test case can be executed many times, in different runs and projects,
  through executions that reference its exact test-case version. That
  repeated execution does not imply that the case is linked to multiple
  suites.
- A copied/forked case starts a separate version history. Its initial
  version may record `copied_from_version_id`, pointing to the exact source
  version. This is provenance, not the within-case history chain.
- Keep `parent_version_id` for the preceding version of the same test case.
  Do not overload it to point across test cases. The new initial version of
  a copy has no `parent_version_id`; subsequent versions form their own chain.
- Remove `parent_test_case_id` unless an independent case-level lineage use
  is identified. The source-version reference already identifies both the
  source case and the exact content copied.

The suite is the authorization boundary: callers either see a suite and its
entire catalog tree or do not see it. Search filters may return a subset of
the caller-visible content, but permission checks do not silently omit
inaccessible cases from an otherwise visible suite.

## Lifecycle and immutability rules

### Draft cases

A case is a draft while no execution references any of its versions.
While it is a draft:

- Existing version content may be edited in place; an edit does not
  automatically create a new test-case version.
- The case may be reclassified by changing its category. Since a category
  belongs to one suite, this also moves the case to that suite.
- These changes require write permission for the current suite and, when
  moving, the destination suite. The destination suite must be visible and
  writable to the caller.
- Forking/copying remains available when a distinct case identity is wanted,
  even if the source case has not been executed.

The API/service must determine draft state by checking executions across
**all** versions of the case, not just the current tip. A submitted version
ID or a prior query result is not proof that the case is still a draft.

### Cases with execution history

Once any execution references any version of a case:

- No version belonging to that case may be changed in place. A content edit
  creates a new version in the same case history.
- The case's category and suite ownership are fixed. Reclassification or
  moving it requires a new case, optionally copied from a selected source
  version.
- Existing executions continue to reference the exact versions they ran.
  Creating a later version must not change their content, category, or
  ownership.
- Rollback must not rewrite a version used by an execution. It can append a
  new version containing selected historical content. Any deletion/rollback
  behavior for unused versions must also preserve the case's version-chain
  invariants.

This rule is case-wide for in-place content edits: once the case has any
execution, even an unexecuted version is not directly editable. This gives
one simple transition from mutable draft to versioned, historically used
case.

## Visibility and permission contract

### Catalog reads

- Every catalog route retains its platform `TEST_CATALOG_READ` gate.
- A shared suite (`project_id IS NULL`) is visible to any caller who passes
  that platform gate.
- A project-owned suite is visible only to a member with
  `TEST_CATALOG_READ_SCOPED` in the suite's project.
- Suite, category, case, and version reads all use that same suite-level
  rule. There is no per-case visibility filtering within a suite.
- Suite visibility must not depend on the suite having a case, category
  visibility must not depend on a category having a case/version, and cases
  must not need a join-table row to be visible.
- Preserve the existing active-suite policy unless intentionally changed:
  an inactive suite and its catalog descendants are not returned by normal
  catalog queries. Run/execution status remains readable according to run
  permissions, with case/version content omitted when catalog visibility is
  unavailable.
- `PROJECT_READ_SCOPED` alone does not grant catalog access.

### Catalog writes

- All writes retain their platform `TEST_CATALOG_WRITE` route gate.
- Writes to a project-owned suite and its descendants require
  `TEST_CATALOG_WRITE_SCOPED` for that suite's project.
- Writes to a shared suite require the platform gate but no project-scoped
  grant.
- Moving an unexecuted case requires write permission in both the source
  suite and destination suite. Validate both sides before changing the
  category reference.
- Creating a fork requires read access to the source version and write access
  to the destination category/suite.
- Restrict/unrestrict as case-level project-scope operations no longer fit
  this model. Remove them or replace them only with explicit suite-level
  ownership operations; do not emulate them by changing a case's project.

Implement the ownership predicate once in the shared project-permission
service/query layer and use it consistently for suite, category, case,
version, mutation, and execution setup checks. Do not treat query visibility
as authorization for a later mutation.

## Execution authorization and history

The run remains owned by its own required project. Do not require the run
project to equal the source suite project.

When creating or populating a run:

1. Require the existing platform execution setup-write and catalog-read
   permissions.
2. Independently validate the caller's setup-write scope for the run project.
3. Recheck visibility of every submitted test-case version using its owning
   suite's project scope. For a project-owned suite, require
   `TEST_CATALOG_READ_SCOPED` in that project; shared-suite versions need no
   project-scoped catalog grant.
4. Validate environment data against the selected version's environment
   shape, as today.
5. Persist the exact version reference on each execution.

This preserves legitimate cross-project use: a user with catalog-read access
to the suite and execution-setup access to another project can use that case
in a run there. Execution readers continue to see run-scoped execution data
according to execution permissions, even when they cannot see the source
suite; omit catalog content unless the reader independently passes the
suite-level catalog visibility check.

Version status-set references, environment-shape references, and execution
status validation remain version-based unless separately redesigned. Moving
category to the case must not accidentally move these version/execution
contracts.

## API and workflow changes

### Suite and category workflows

- Create a suite with its optional project owner. The suite can be queried
  immediately, even when it has no categories or cases.
- Create categories under a visible, writable suite. Return them from
  category queries even when unused. This removes the current
  create-category/select-category dependency on an existing visible case.
- Category query filters include suite identity/name and category identity/
  name. A category response identifies its owning suite.
- Suite query returns the suite's categories and cases according to the new
  tree, with each case's tip and ordered history. Keep pagination and the
  existing list-query contract, but ensure pagination applies to the entity
  being queried rather than multiplying rows through category/case joins.
- Suite and category deletion/archival must not orphan descendants or erase
  execution history. Define and implement one explicit policy before
  removing the old link-based deletion guards. Recommended MVP behavior:
  retain soft deletion for suites; allow category deletion only when it has
  no cases; allow deletion of a case only when it has no executions, and
  otherwise retain it. If case archival is introduced, it must preserve
  execution references and clearly define whether archived cases appear in
  catalog queries.

### Cases, versions, and forks

- Case creation requires a category ID; project scope is derived from the
  category's suite. Initial version content remains part of the creation
  operation.
- Remove APIs and request fields for linking/unlinking existing cases to
  suites. A case is not attachable to a second suite.
- Replace category-on-version updates with category-on-case reassignment.
  Permit reassignment only while the case has no executions.
- Change version edit behavior to update the selected version in place while
  the case has no executions. Once the case has any executions, disallow
  in-place edits and append a child version to the same-case chain.
- Fork/copy takes a source version and destination category, creates a new
  case and initial version from the source snapshot, and records the
  source-version provenance separately from `parent_version_id`.
- A fork is a snapshot, not a live link. Later source edits do not cascade
  into the copied case.
- Replace case-level restrict/unrestrict endpoints and their
  `parent_test_case_id` response fields with the fork workflow and
  `copied_from_version_id` provenance, if those operations are still needed.

### Query filters and response shapes

Remove case project fields and version category fields from query schemas and
responses. Replace them with:

- suite project ID/name in suite responses;
- suite ID/name in category responses;
- category ID/name and derived suite/project information in case responses,
  as useful to clients;
- source-version provenance on copied cases or their initial version.

Update all filter construction to follow the ownership tree. Project filters
match `TestSuites.project_id`; category filters match the case's category;
case/version filters must be constrained through a visible, active suite.
Keep IDs exact, text matching behavior, OR-across-query-objects,
AND-within-object, stable ordering, and pagination unless a contract change
is explicitly needed.

## Refactor work sequence

### 1. Lock the target contracts

- Confirm the entity tree and the draft-to-executed transition above.
- Specify suite/category/case create, query, edit, archive/delete, and fork
  request/response shapes.
- Specify whether case/category movement before first execution is supported
  by the API or whether moving is performed only by copy. If supported, use
  the two-suite authorization rule above.
- Decide the exact case deletion/archive policy before removing current
  unlink behavior.

### 2. Change persistence and shared visibility

- Update models and relationships: add suite project ownership, category
  suite ownership, and case category ownership; remove the suitcase
  association and case project/parent-case ownership fields.
- Remove category ownership from test-case versions. Keep version parent
  references constrained to the same case; add a separate source-version
  provenance reference for forks.
- Update model exports and relationship declarations.
- Rebuild the shared visibility query layer around suite ownership and
  active-suite state. Provide consistent visible-suite, visible-category,
  visible-case, and visible-version query builders.
- Recreate the proof-of-concept schema/bootstrap as needed. No data migration
  or dual-schema compatibility path is required.

### 3. Refactor catalog services and API schemas/routes

- Rewrite suite query and create/update/delete operations for owned
  categories/cases; remove link, unlink, and link-retention rules.
- Rewrite category create/query behavior so unused categories remain
  visible within their suite; apply suite-scoped uniqueness.
- Rewrite case create/query/edit/delete and version history operations around
  category-derived ownership and the execution-existence rule.
- Add the transactional fork operation and distinct source-version
  provenance.
- Remove case restrict/unrestrict behavior unless replaced by an explicit
  suite-level operation.
- Update Pydantic API/service schemas and routers in the same contract change;
  do not retain obsolete fields as silent compatibility aliases.
- Keep atomic writes, authenticated actor injection, list response shape,
  and query error behavior consistent with the backend architecture.

### 4. Refactor all execution catalog checks

- Replace every case-project visibility lookup in run create/populate and
  execution read/update paths with version-to-case-to-category-to-suite
  ownership checks.
- Ensure historical versions use their suite's current ownership boundary;
  do not authorize from a client-supplied suite ID or prior suite query.
- Preserve run-project authorization as a separate check.
- Review every response that embeds a test-case version so catalog content
  is omitted when suite visibility fails, while permitted execution results
  remain available.
- Check status-set and environment-shape behavior remains unchanged by the
  category relocation.

### 5. Update frontend workflows

- Make suite/project ownership the first selection or creation context.
- Allow category creation and selection before any test case exists.
- Remove project selection from individual case creation and remove case
  linking/unlinking between suites.
- Allow in-place draft edits and category/suite reassignment only before
  first execution; after execution, offer version creation or fork/copy
  instead.
- Make fork UX require a destination suite category and show that the copy
  is independent, with source-version provenance.
- Update suite/category/case filters and display fields to match the new
  response contract.
- In run setup, continue selecting exact versions and support versions from
  any suite the user can read, independently of the run's project.

### 6. Align architecture documentation and verify behavior

- Update the test catalog and test execution architecture documents only
  after implementation matches the target contract.
- Update the backend overview's shared visibility description and source
  references; remove obsolete case-project and suitcase descriptions.
- Search for stale references to `Suitcases`, `project_id` on cases,
  `category_id` on versions, `parent_test_case_id`, restrict/unrestrict, and
  visibility based on visible linked cases.
- Validate the end-to-end permission matrix and lifecycle cases below. Do
  not use old behavior as the acceptance contract.

## Acceptance criteria

### Ownership and category lifecycle

- A user with catalog access can create a suite and see it before it has
  categories or cases.
- A user can create/select a category before any case exists; it remains
  visible to authorized users and is not duplicated merely because it is
  unused.
- Categories with the same name can exist in different suites, but duplicate
  names within one suite follow the defined uniqueness rule.
- A case is returned through one category and one suite only; no API can
  attach it to another suite.
- Project scope for a case and version is derived only from the owning
  suite.

### Permissions and execution

- Shared suites require the platform catalog gate, not a project grant.
- Project-owned suites require membership and the appropriate catalog
  project permission for suite, category, case, and version reads/writes.
- A caller cannot infer visibility from knowing a suite, case, or version ID.
- A caller with access to a source suite and setup-write scope in a different
  run project can create executions there; run setup still checks both
  independent scopes.
- An execution reader lacking catalog access can read allowed execution
  data, but receives no case/version content.
- Inactive suites follow the documented catalog visibility policy without
  breaking run-level execution-history access.

### Draft, version, and fork behavior

- Before any execution exists for a case, editing version content updates
  the selected version in place and does not create another version.
- Once any execution exists for any version of the case, in-place version
  edits and category/suite changes are rejected.
- After execution, a content edit creates a new version whose
  `parent_version_id` points to the prior version of the same case.
- A fork creates a different case ID and a new root version with no
  same-case parent; its copy provenance points to the exact source version.
- Editing the source after a fork does not change the fork. Existing
  executions continue to reference their original version IDs.

## Documentation basis

This plan uses the current
[test catalog architecture](./architecture_test_catalog.md),
[test execution architecture](./architecture_test_execution.md),
[security architecture](./architecture_security.md),
[projects architecture](./architecture_projects.md), and
[backend architecture overview](./architecture.md). It intentionally does
not rely on the other refactor-plan documents.
