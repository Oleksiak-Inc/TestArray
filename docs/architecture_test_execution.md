# Test execution architecture

This document describes the implemented test-execution workflow and its
authorization rules. Test execution is project-scoped through the parent run.
An authorized execution read includes the exact linked test-case-version
content needed to understand and perform that execution; it does not grant
permission to browse the wider test catalog.

## Domain model

### Runs

A run belongs to one project and contains one or more executions. Its lifecycle
is separate from each execution's lifecycle:

- Creation sets `created_at` and `created_by`.
- Starting sets `started_at` and `started_by`.
- Closing sets `done_at` and `done_by`.
- A run cannot be reopened. It may be closed while executions are incomplete.
  Closing locks its executions but does not complete them. Any execution still
  marked running is stopped in the same transaction, with a revision timestamped
  at run closure.

The run's project is the scope anchor for execution reads and writes.

### Executions and revisions

An execution is the stable identity for one test-case-version/environment
instance in a run. `executions` contains only identity and coordination data:

- `id`, `run_id`, `test_case_version_id`, and `created_by`
- `timeline_sequence`, an execution-local counter used to order revisions and
  attachment uploads together

Execution state is stored as immutable full snapshots in
`execution_revisions`. Each revision contains its per-execution revision
number, timeline sequence, action label, timestamp and actor, plus the complete
state after the change:

- assignee
- start and completion timestamps/actors
- `running`, indicating whether active-time accumulation is in progress
- `state`, a descriptive string for the state after this revision
- status and actual result
- environment JSONB
- validity

The latest revision is authoritative for current state. API current-state
responses are projections of that revision. Adjacent snapshots can be
compared to reconstruct state changes; the `action` is explanatory metadata,
not an event payload. There are no mutable duplicate state fields on
`executions`, and no `updated_at`/`updated_by` execution columns. The API
returns `revision_number`, `revision_created_at`, and `revision_created_by`
instead.

`running` is the only field used for time accumulation: true means that the
active interval continues from the revision timestamp; false means it is
stopped. It is false before start, after a pause, after completion, after
invalidation, and when run closure stops an execution. `state` is a descriptive
string, not a timing input. The backend assigns transition labels such as
`"Paused"` and `"In progress"`; pause/resume requests do not accept state
values. Each revision records the resulting values; earlier revisions describe
their historical state, not the current state.

The following changes create a revision:

- A new execution starts with `running=false` and state `"Not started"`.
Initial execution creation occurs during run creation or population.
- A changed assignment.
- Starting an execution.
- Pausing or resuming an execution.
- An execution-work update that changes at least one value.
- Invalidating an execution.
- Completing an execution.
- Initial creation of an invalidation replacement.

A no-op assignment or update does not create a revision. File uploads do not
create revisions; they are separately ordered attachment lifecycle changes.

### Completion

Completion is an explicit, terminal execution transition. It records
`completed_at` and `completed_by` in a final revision. Completion is not
inferred from status, actual result, environment, or attachment presence.

An execution must be valid, started, and in a started, open run to be
completed. Once completed, it cannot be assigned, started, updated,
invalidated, or receive new attachments. There is no reopen operation.

Progress is derived from completed executions divided by total executions.
Completion duration is elapsed wall-clock time from `started_at` to
`completed_at`; it does not claim to measure active testing time.

### Attachments and historical presence

Attachments are independent artifacts with a direct many-to-one
`attachments.execution_id` reference. Their metadata and file path stay on the
attachment row. They do not refer to revisions, and revision rows do not store
attachment ID arrays. The current product supports upload and read/download;
it has no detach or delete operation, so membership is append-only.

Each attachment records `attached_sequence`, allocated from the parent
execution's `timeline_sequence`. A revision records its own sequence from the
same counter. For a history response at sequence `R`, the backend includes
attachments whose `attached_sequence <= R`. It returns the attachment IDs and
response-level metadata, including filename, uploader, and upload timestamp.
This lets the history UI show the files present at each snapshot and when
they were uploaded without duplicating attachment ownership in revision
storage.

The physical file is stored separately from PostgreSQL. File deletion/retention
is not part of this lifecycle; removing file bytes must not remove metadata
needed for history.

### Ordering and transaction coordination

Timestamps alone do not guarantee a total ordering for actions close together.
All revision and attachment writes lock in this order:

1. Lock the parent run, preventing a concurrent run closure from racing with
   the operation.
2. Lock the execution identity.
3. Allocate the next `timeline_sequence`.
4. Persist the state snapshot or attachment metadata in the same transaction.

Bulk assignment locks parent runs by ID before locking executions by ID. Run
population and closure lock the run row as well. This ensures that a write
commits before closure or is rejected after closure, and that attachment
presence can be reconstructed deterministically.

## Authorization

Platform permissions gate API access. Project-scoped permissions are then
checked through the caller's project membership and role; a platform grant
does not grant project access.

| Operation | Platform permission | Project permission |
|---|---|---|
| Read runs, executions, revision history, and linked test-case-version content for those executions | `TEST_EXECUTION_READ` | `TEST_EXECUTION_READ_SCOPED` |
| Create/populate runs | `TEST_EXECUTION_SETUP_WRITE` and `TEST_CATALOG_READ` | `TEST_EXECUTION_SETUP_WRITE_SCOPED`; plus `TEST_CATALOG_READ_SCOPED` for project-owned suites containing submitted versions |
| Start/close a run | `TEST_EXECUTION_SETUP_WRITE` | `TEST_EXECUTION_SETUP_WRITE_SCOPED` |
| Assign, start, update, complete, or invalidate an execution | `TEST_EXECUTION_WRITE` | `TEST_EXECUTION_WRITE_SCOPED` |
| Upload or query attachment metadata | `TEST_EXECUTION_WRITE` | `TEST_EXECUTION_WRITE_SCOPED` |
| Download an attachment | `TEST_EXECUTION_READ` | `TEST_EXECUTION_READ_SCOPED` |

History and execution authorization is based on the parent run's project.
The linked test-case-version snapshot is part of the execution representation
and does not require independent catalog-read permission. This does not grant
access to catalog query endpoints or unrelated catalog records.

## Workflow and validation

### Setup and environment

Run creation and population select exact test-case-version IDs and provide
environment values. The service validates every version/environment pairing
against the version's environment shape before committing anything. A shape
defines field types, nullability, presence requirements, and `x-mutability`
(`mutable` or `immutable`). Environment values are snapshotted in the initial
execution revision. Later patches may include only mutable top-level
properties; the full resulting environment is validated again.

Creation of a run and all its executions/revisions is atomic. Population is
also atomic and is allowed before or after run start, but not after run
closure. Repeated version/environment pairs create distinct executions.

### Assignment, start, and work

Assignment is allowed before execution start while the run is open, or while a
started execution is paused in an open, started run. It is not allowed while
the execution is running. An assignee must be a member of the run's project.
A changed assignment creates a revision; assigning the same user again does
not. A paused execution must be assigned to the caller before it can be
resumed. See the [execution assignee handoff refactor](./refactor_execution_assignee_handoff.md)
for the rationale and implementation record.

A run must be started before an execution can be started. The execution must
be valid, not already started, and assigned to the caller. Starting records
the timestamp and caller in a revision, with `running=true` and state
`"In progress"`.

Pausing requires a valid, started, running execution in an open, started run.
It creates a `paused` revision with `running=false` and state `"Paused"`.
Resuming requires a valid, started, stopped execution in an open, started run;
it creates a `resumed` revision with `running=true` and state `"In progress"`.
Repeated pause/resume requests that do not change the running state are
rejected. The `running` boolean alone controls active-time accumulation.

Execution work updates and attachment uploads require an open, started run and
a valid, started, running execution. Completion may occur while stopped; its
revision always sets `running=false`, so no time is accumulated after the last
pause. Invalidation also stops an active interval and marks the original
execution not running.
Updates are patches: omitted fields remain unchanged and explicit `null`
clears nullable `status_id` or `actual_result`. Environment updates are
object patches. A changed update produces a full snapshot; a no-op save does
not.

Closing a run remains terminal and does not complete incomplete executions.
Within the same transaction, it creates a `run_closed` stop revision for each
execution still marked running, using the run's `done_at` as the interval end.
Already paused executions remain stopped. This prevents a closed run from
leaving executions that appear to be actively running.

### Invalidation

Only a started execution in a started, open run may be invalidated. The
original receives an invalidation revision, and a replacement identity plus
initial revision is created atomically. The replacement keeps the same
test-case version and environment, but resets assignment, start, status,
result, completion, and validity to initial values. An `INVALIDATION`
execution relationship links the two. Attachments remain with the original
execution.

### Attachments

Uploading requires an open run and a valid, started, running, incomplete
execution. The upload is validated and the file is written before attachment
metadata is committed. If the database operation fails, the transaction is
rolled back and the uploaded file is removed. Uploading does not create an
execution revision, but consumes a timeline sequence and is visible in
subsequent revision-history snapshots.

## API contract

Existing run and current-execution workflows remain in place. Current-state
responses keep their general shape; mutable state values come from the latest
revision. `updated_at`/`updated_by` have been replaced by latest-revision
metadata, and completion fields have been added.

Existing routes:

- `POST /runs/query` returns visible run summaries without executions.
- `POST /runs/with-executions/query` returns visible runs with latest
  execution state and linked test-case-version details; it remains available
  for compatibility.
- `POST /runs/{run_id}/execution-filters/query` returns whole-run filter
  options and progress counts for the execution page.
- `POST /runs/{run_id}/executions/query` returns compact, server-filtered
  execution rows in complete environment-group windows.
- `POST /runs/{run_id}/executions/refresh` rechecks access for the submitted
  execution IDs and returns only changed compact rows.
- `POST /runs`
- `POST /runs/populate`
- `POST /runs/{run_id}/start`
- `POST /runs/{run_id}/done`
- `POST /executions/get`
- `POST /executions/{execution_id}/start`
- `POST /executions/assign`
- `POST /executions/update`
- `POST /executions/invalidate`
- `POST /executions/{execution_id}/attachments`
- `POST /executions/attachments/query`
- `GET /executions/attachments/{attachment_id}/download`

New routes:

- `POST /executions/{execution_id}/complete` records the explicit terminal
  completion and returns the completed state in the existing list-wrapped
  response style.
- `POST /executions/{execution_id}/pause` and
  `POST /executions/{execution_id}/resume` accept an empty JSON object and
  record the transition and backend-assigned state (`"Paused"` or
  `"In progress"`) in a revision.
- `POST /executions/history/query` accepts one or more execution IDs and
  returns chronological revisions with snapshot fields, actor/time/action,
  and attachment IDs/metadata derived at each revision sequence. It uses
  offset/limit pagination.

The frontend does not send revision numbers or snapshots. The backend decides
whether a write changes state and creates a revision as needed.

The execution page uses the run summary, filter-options, and compact-window
routes rather than loading all execution details into the browser. It applies
filters server-side, keeps only the active row window, and periodically
revalidates that window. The full wizard representation is still loaded on
demand with `POST /executions/get`.

The migration backfills running/state values for existing revision snapshots
from their start/completion/validity fields. Existing history has no
pause/resume transitions, so it cannot establish accurate active duration for
time before this feature; active-time aggregation must not treat legacy
wall-clock intervals as measured active time. For already-closed runs, it adds
a `run_closed` revision at the recorded closure time for any execution that
would otherwise remain marked running.

## Frontend behavior

The run page displays completed count separately from run closure. The
execution dialog keeps existing assignment, start, update, and attachment
workflows, adds explicit pause/resume and completion actions, and locks
execution-work editing while stopped, after completion, or after run closure.
The dialog displays the current running flag and descriptive state, and its
history control shows those values for each revision. The run execution list
also distinguishes running and stopped executions. The frontend does not
reconstruct revision diffs or attachment timelines.

## Migration and known history boundary

The Alembic revision backfills one `legacy_snapshot` revision for each
existing execution using the current stored values. Since legacy executions
did not record their own creation time or state history, the backfill uses the
latest available timestamp among `updated_at`, `started_at`, run creation, and
existing attachment uploads. The actor is selected from `updated_by`, then
`started_by`, then execution creator. Existing attachments are ordered by
upload timestamp and treated as present in this baseline snapshot. Earlier
changes cannot be reconstructed from the old mutable rows.

After backfill, the migration removes execution-state columns and their
indexes from `executions`. New execution writes use only revisions.
