# Historical refactor and design archive

> Historical material consolidated on 2026-12-05. The source documents'
> content is preserved below, with normalized heading levels and added
> status metadata; these are not current implementation specifications. See
> [test execution architecture](./architecture_test_execution.md),
> [test catalog architecture](./architecture_test_catalog.md), and
> [frontend flow](./frontend/frontend_flow.md) for current behavior.

## Archive status

| Original document | Status |
|---|---|
| [Execution revision refactor plan](#execution-revision-refactor-plan) (`execution_revision_refactor_plan.md`) | Implemented; historical design and implementation record. The current behavior contract is architecture_test_execution.md. |
| [Test catalog ownership refactor plan](#test-catalog-ownership-refactor-plan) (`refactor_test_catalog_ownership_plan.md`) | Implemented; historical plan. The current behavior contract is architecture_test_catalog.md. |
| [Test suite creation plan](#superseded-test-suite-creation-plan) (`refactor_test_suite_creation_plan.md`) | Superseded; historical pointer to an obsolete suite-composition workflow. |
| [Test catalog atomic creation design](#superseded-test-catalog-creation-design) (`test_catalog_atomic_creation_design.md`) | Superseded; historical pointer to an obsolete atomic suite-composition workflow. |

---

<!-- Original file: execution_revision_refactor_plan.md. Status: Implemented; historical design and implementation record. The current behavior contract is architecture_test_execution.md. -->

## Execution revision refactor plan

## Implementation status

Implemented in the backend, API, database model, and execution UI. The
decisions below resolve the policy questions that were open in this plan:

- Completion is terminal; no reopen workflow is included.
- Attachments are append-only; detach/delete is not currently supported.
- A run may close with incomplete executions, which remain incomplete but are
  locked by run closure.
- Creation, changed assignment, start, changed execution work, invalidation,
  replacement creation, and completion create revisions. No-op writes and
  attachment uploads do not create revisions.

## Goal

Replace the mutable execution-work record with a stable execution identity and
an ordered history of immutable execution revisions. A revision is a snapshot
of execution state after a meaningful change, not an event-log entry or a
field-level diff. The latest revision is the current execution state.

The refactor should put most of its complexity in the backend and data model.
Existing frontend calls and their general response shapes should remain
compatible. Add a separate history API for the new historical view.

## Design principles

- An execution is the stable identity of one test-case-version/environment
  instance in one run.
- Execution state changes produce immutable, ordered revisions.
- Revisions store snapshots. Diffs and intermediate state can be reconstructed
  by comparing adjacent revisions.
- An explicit completion action marks an execution finished. Status, result,
  environment edits, and attachments do not implicitly mean it is complete.
- A finished execution cannot be changed: no more revisions, assignments,
  starts, attachment additions/removals, or other execution activity.
- Closing a run remains a separate operation. It locks the run and its
  executions, but does not silently mark unfinished executions complete.
- Attachments are independent artifacts owned by an execution, not by a
  revision. Their presence at a historical revision is derived for API
  responses and is not stored as an attachment-ID snapshot on the revision.
- Preserve the existing permission checks and frontend-facing API contracts
  wherever practical.

## Data model

### `executions`: stable identity and ordering coordination

Keep the execution's identity and immutable references here:

- `id`
- `run_id`
- `test_case_version_id`
- creation metadata, if it remains useful as identity-level provenance

The references identify the execution and do not change over its lifetime.
Execution state such as status, actual result, environment, assignment,
started/completed state, validity, and updater metadata moves into revisions.

One small piece of mutable technical bookkeeping is needed to order revisions
and attachment lifecycle changes for the same execution. Keep a monotonically
increasing `timeline_sequence` counter on the execution identity row. It is
not user-facing execution state; it serializes and orders state snapshots and
attachment changes without adding a revision foreign key to attachments.
Writers lock the execution row, increment the counter, and persist the
resulting sequence value in the revision or attachment row in the same
transaction.

### `execution_revisions`: immutable snapshots

Add a revision table with, at minimum:

- `id`
- `execution_id`
- `revision_number`, ordered per execution
- `timeline_sequence`, ordered together with attachment lifecycle changes
- `created_at`
- `created_by`
- `action`/reason, such as `created`, `assigned`, `started`, `updated`,
  `completed`, `reopened` (if supported), or `invalidated`
- snapshot values for state at this revision:
  - `assigned_to`
  - `started_at` and `started_by`
  - `completed_at` and `completed_by`
  - `status_id`
  - `actual_result`
  - `environment`
  - `valid`

Keep important references (`assigned_to`, `started_by`, `completed_by`,
`status_id`, `created_by`) relational. Store the flexible environment
snapshot as JSONB. Avoid storing a redundant full JSON document that hides
queryable relationships.

Use a unique constraint on `(execution_id, revision_number)` and an index
supporting retrieval of the latest revision per execution. Revisions are
append-only. The latest revision is authoritative for the current state; no
mutable duplicate of those state fields should remain on `executions`.

The `action` is explanatory metadata for why a snapshot was created. It is
not a substitute for the snapshot and is not the source of state.

### Attachments: execution-owned artifacts with an ordered lifetime

Keep `attachments.execution_id` as the direct many-to-one ownership reference.
An attachment is its own artifact with upload metadata and a stored file; it
does not reference a revision, and revisions do not persist attachment ID
lists.

To reconstruct attachment presence at a revision, give each attachment
lifecycle boundary an execution-local `timeline_sequence`:

- On upload, store the attachment's existing upload timestamp plus the
  sequence at which it became attached.
- If detach/removal is supported, retain the attachment metadata as a
  tombstone and record the detach timestamp and sequence. Do not cascade away
  the metadata needed to reconstruct history.
- Do not move an attachment between executions. If that capability is ever
  required, define its ownership interval explicitly rather than silently
  rewriting `execution_id`.

For a revision at sequence `R`, the response's attached-ID list is derived
from attachments whose attach sequence is at or before `R` and whose detach
sequence is absent or after `R`. This produces historical presence while
keeping current ownership and artifact metadata on the attachment rows.
The derived list exists in the history API response only; it is not stored in
the revision row.

Detach is not part of the current product, so attachment membership is
append-only and the derivation uses upload/attach sequence alone. If detach is
added later, retain tombstone/lifecycle metadata as described above. Deleting
the physical file is a separate retention decision; deleting file bytes must
not erase the metadata needed by history.

### Ordering and transaction rules

Timestamps are useful display data but are not a reliable total ordering when
two actions happen close together or transactions commit in a different
order. Use the execution-local sequence for deterministic reconstruction.

Every writer that creates a revision or attachment lifecycle boundary must:

1. Lock the execution identity row.
2. Recheck run/execution lifecycle and permissions under that lock.
3. Allocate the next `timeline_sequence`.
4. Persist the state change and its revision (or attachment boundary)
   atomically.

Revision numbers increment only for revisions; timeline sequence numbers may
have gaps between revisions because attachment actions also consume sequence
values. Run closure must coordinate with these same writes so no revision or
attachment can commit after the run is closed.

## Lifecycle and state transitions

### Creation and population

- Creating/populating an execution creates its identity and initial revision
  in the same transaction.
- The initial revision contains the initial environment snapshot and all
  initial execution state.
- Preserve atomic run creation/population behavior: failed validation or
  persistence leaves no partial run/execution/revision records.

### Assignment

- Assignment remains available before execution start and while the run is
  open, under the existing execution-write permissions.
- Successful assignment creates a revision, even though it does not start
  the execution.
- Bulk assignment remains atomic across the submitted execution IDs. Each
  changed execution gets its own next revision.
- Reject assignment after completion, execution start, or run closure.

### Start and updates

- Starting an execution creates a revision containing `started_at` and
  `started_by`.
- Keep the existing requirements: the run must be started and open, execution
  valid and not already started, and the caller must be its assignee.
- A meaningful execution-work update creates a new full snapshot revision.
- A no-op save should not create a revision.
- Keep current status-set and environment-schema/mutability validation.

### Attachments

- Upload continues to create an attachment associated directly with the
  execution.
- The upload and its attachment lifecycle sequence are committed atomically.
- A failed upload must not leave a successful attachment boundary or a
  revision/state change claiming success.
- Upload remains subject to existing file validation and authorization, and
  additionally rejects completed executions and closed runs.
- If detach is implemented, it records a lifecycle boundary on the attachment
  and is rejected after execution completion or run closure.

### Completion and run closure

- Add an explicit “complete execution” action. It creates a final snapshot
  revision with `completed_at` and `completed_by`.
- Completion is not inferred from status, actual result, environment, or
  attachment presence.
- Completion is terminal unless an explicit reopen workflow is later chosen.
  The initial implementation should not add reopen unless the product
  requires it; a finished execution remains immutable.
- Run closure remains its own `done_at`/`done_by` transition and keeps its
  existing setup-write permissions.
- A run may close with incomplete executions, matching current behavior.
  Incomplete executions become locked by run closure but remain incomplete.
- Progress is derived from each execution's latest revision:
  completed count / execution count. Completion duration can be derived from
  `started_at` and `completed_at`; it is elapsed wall-clock time, not active
  testing time.

### Invalidation/replacement

- Invalidation of a started execution creates a revision marking the original
  invalid, then creates the replacement execution and its initial revision
  atomically.
- Preserve the current relationship link from invalidated execution to
  replacement.
- Attachments remain associated with the original execution. They are not
  copied to the replacement.
- Reject invalidation after execution completion or run closure.

## API compatibility and permissions

### Keep existing frontend workflows

Preserve the current endpoints, request shapes, and list-wrapped response
conventions where possible:

- `POST /runs/query`, `/runs/{run_id}/start`, and `/runs/{run_id}/done`
- `POST /executions/get`
- `POST /executions/{execution_id}/start`
- `POST /executions/assign`
- `POST /executions/update`
- `POST /executions/{execution_id}/attachments`
- attachment metadata query and download routes
- invalidation route

These APIs continue to return the current execution state, but that state is
assembled from the latest revision. Existing fields such as `status_id`,
`actual_result`, `environment`, assignment/start fields, and attachment
metadata remain in their current general response locations. Add completion
fields (`completed_at`, `completed_by`) and optionally latest revision
metadata (`revision_number`, `revision_created_at`, `revision_created_by`)
without changing the meaning of existing fields.

The frontend should not have to submit a revision number or construct
revision snapshots. The backend decides whether a request changes state and
creates the appropriate revision. `POST /executions/update` keeps accepting
the current patch-style payload and returns the familiar one-element list.

### Add completion API

Add a separate explicit completion route, for example:

`POST /executions/{execution_id}/complete`

It accepts the execution ID, applies the existing execution-write platform
and project-scoped permission pair, validates that the execution is started,
valid, incomplete, and in an open run, writes the completion revision
transactionally, and returns a familiar one-element response with current
execution data plus completion metadata.

### Add history API

Add a separately authorized history query, for example:

`POST /executions/history/query`

It accepts execution IDs (one or more) with the repository's existing
query/pagination conventions. It returns revisions in chronological order
with revision number, timestamp, actor identity/display data, action label,
snapshot fields, and derived attachment IDs for that revision.

The attachment IDs are computed from the independently stored attachment
lifecycle sequences; they are not read from a persisted ID array on the
revision. If attachment metadata is needed by the history view, return it as
a response-level enrichment while retaining IDs as the stable linkage.

### Permissions and visibility

- Do not introduce new permission categories for revisions.
- Current execution reads/history use the same platform
  `TEST_EXECUTION_READ` and project-scoped `TEST_EXECUTION_READ_SCOPED` checks
  as execution reads.
- Completion, assignment, start, update, invalidation, attachment upload, and
  attachment detach use the existing execution-write platform and
  project-scoped permission checks appropriate to each current operation.
- Run start/closure retain the existing setup-write platform and
  project-scoped permissions.
- History authorization is based on the parent execution's run/project, not
  on whether the caller can currently see the linked test-case version.
- The historical proposal below to omit linked test-case content unless the
  caller has independent catalog authorization was not adopted. The current
  policy is that `TEST_EXECUTION_READ` plus
  `TEST_EXECUTION_READ_SCOPED` grants the complete linked version content
  needed to understand an accessible execution; it does not grant access to
  unrelated catalog queries or records. See the current
  [test execution architecture](./architecture_test_execution.md) and
  [test catalog architecture](./architecture_test_catalog.md).

## Frontend scope: intentionally small

Keep existing execution table, assignment/start actions, editing controls,
attachment upload, and current-state response handling. The backend absorbs
the revision persistence and current-state projection.

Add only the UI needed to expose new concepts:

- Show execution completion/progress based on `completed_at`, distinct from
  run closure.
- Add an explicit complete action in the execution wizard.
- Disable work edits and attachment additions/removals once the execution is
  complete; continue to respect run closure as a separate lock.
- Add a history icon/button in the wizard.
- On activation, call the history API and display the ordered revisions,
  actor/time/action, and snapshots/diffs.
- Each revision response includes the attachment IDs that were present at
  that revision, derived by the backend. The frontend does not reconstruct
  attachment timelines itself.

Keep the existing frontend's current-state API usage intact; the history
button is the only new read workflow.

## Documentation and implementation sequence

1. **Policy choices resolved**
   - Completion is terminal; no reopen workflow is included.
   - Attachments are append-only; detach/delete is not currently supported.
   - Run closure with incomplete executions remains allowed.
   - Creation, changed assignment, start, changed execution work, invalidation,
     replacement creation, and completion create revisions. No-op writes and
     attachment uploads do not create revisions.
2. **Finalize schema and ordering**
   - Define revision snapshot columns and constraints.
   - Define attachment attach/detach lifecycle metadata.
   - Define transaction locking and sequence allocation shared by revisions
     and attachment changes.
3. **Implement database models and schema**
   - Add revision model/table and indexes.
   - Add execution-local timeline ordering bookkeeping.
   - Add attachment lifecycle fields only if detach/history requires them.
   - Remove mutable execution-state columns only after all read/write paths
     have moved to revisions.
4. **Implement backend read projection**
   - Centralize “latest revision per execution” query/helper.
   - Update run query, execution get/start/update/assignment responses, and
     all related serializers to expose current state from the latest
     revision.
5. **Convert backend writes transactionally**
   - Creation/population, assignment, start, updates, attachments,
     invalidation/replacement, completion, and run closure coordination.
   - Ensure lock ordering is consistent and completion/closure cannot race
     with a write.
6. **Add history and completion endpoints**
   - Add Pydantic request/response models.
   - Apply existing permission and visibility rules.
   - Compute revision attachment-ID lists from lifecycle sequence ranges.
7. **Add minimal frontend changes**
   - Completion action/state and progress display.
   - History icon and revision-history panel.
   - Preserve all existing current-state API flows.
8. **Update architecture documentation**
   - Replace the mutable-snapshot/update timestamp description with the
     revision model.
   - Document completion versus run closure, permissions, attachment
     timeline reconstruction, and API response compatibility.
9. **Validate without adding/running automated tests unless explicitly
   requested**
   - Use targeted static checks, application build/type checks, and manual
     API/UI verification as appropriate, respecting the repository's
     no-tests instruction.

## Important edge cases to cover during implementation

- Two simultaneous updates or attachment uploads to one execution must receive
  deterministic, non-conflicting timeline order.
- An upload that writes bytes but fails to persist metadata must clean up the
  file and must not appear in revision attachment lists.
- Completion racing an update or upload must result in one clear ordering:
  either the operation commits before completion, or it is rejected after
  completion.
- Run closure racing an execution write must similarly prevent writes from
  committing after closure.
- An execution completed before run closure remains complete; an unfinished
  execution at closure remains incomplete but locked.
- An attachment uploaded after revision N must not appear in N's attachment
  list; an attachment detached after N must still appear in N's list but not
  later revisions.
- Invalidated execution history and attachments remain attached to the
  invalidated execution; replacement begins with its own initial revision.
- Readers without catalog access still receive permitted execution history
  but not hidden test-case-version content.
- A no-op save does not create meaningless duplicate revisions.
- Bulk assignment either updates all selected executions and creates the
  corresponding revisions, or changes none.

## Deliberate non-goals

- Storing a JSONB array of all revisions on the execution row.
- Storing an attachment-ID list in each revision row.
- Making attachments point to a revision.
- Requiring frontend clients to calculate diffs or send snapshot documents.
- Adding a new permission system for history.
- Treating `updated_at` as a completion signal or as a substitute for
  execution history.
- Reconstructing active hands-on test duration from wall-clock timestamps.

---

<!-- Original file: refactor_test_catalog_ownership_plan.md. Status: Implemented; historical plan. The current behavior contract is architecture_test_catalog.md. -->

## Test catalog ownership refactor plan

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

---

<!-- Original file: refactor_test_suite_creation_plan.md. Status: Superseded; historical pointer to an obsolete suite-composition workflow. -->

## Superseded test suite creation plan

This plan describes an earlier suite-composition workflow and is retained
only as a historical pointer. It is not the current product contract.

Use the [test catalog architecture](./architecture_test_catalog.md) for the
current ownership, API, visibility, and database rules, and the
[frontend flow](./frontend/frontend_flow.md#test-catalog) for the UI sequence.

---

<!-- Original file: test_catalog_atomic_creation_design.md. Status: Superseded; historical pointer to an obsolete atomic suite-composition workflow. -->

## Superseded test catalog creation design

This design described an earlier draft-first, atomic suite-composition
workflow. It is not the current product contract: related catalog records are
created through their dedicated flows, and suites are created empty before
categories and cases are added.

Use the current [test catalog architecture](./architecture_test_catalog.md)
for ownership, API, visibility, and database rules, and the
[frontend flow](./frontend/frontend_flow.md#test-catalog) for the UI sequence.
