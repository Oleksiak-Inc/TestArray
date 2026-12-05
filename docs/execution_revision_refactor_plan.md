# Execution revision refactor plan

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
- Preserve the existing rule that execution state may be visible even when
  linked test-case content is not; omit catalog content unless independently
  authorized.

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
