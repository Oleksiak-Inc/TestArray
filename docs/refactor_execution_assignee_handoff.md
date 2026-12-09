# Execution assignee handoff refactor

## Status

Implemented in the backend, API behavior, and execution UI. The current
behavior contract is also described in
[test execution architecture](./architecture_test_execution.md) and
[frontend flow](./frontend/frontend_flow.md).

## Assessment

Allowing reassignment without invalidating the execution is a good fit for the
revision model. The execution identity and its work history remain intact, and
an assignment change is represented naturally by a full-state revision.
Invalidation continues to mean that an execution is no longer valid and needs
a replacement, not simply that ownership changed.

The safe boundary is whether work is actively in progress:

- Before the execution starts, assignment can change as it does today.
- While the execution is paused, assignment can change without altering its
  work, start metadata, or paused state.
- While it is running, assignment is locked. The user must pause it, change
  the assignee, then resume it.

This keeps the current operator's active interval attributable and avoids
changing responsibility in the middle of work.

## Implemented behavior

The existing `POST /executions/assign` contract and revision model support
changed assignment when the execution is either not yet started or is started
but paused. For an already-started execution, eligibility requires all of the
following:

- The parent run has started and remains open.
- The execution is valid, incomplete, and not running.
- The execution has a start timestamp.

The pre-start path is available in an open run, whether or not that run has
started. In either path, a non-null assignee must be a member of the run's
project. Clearing the assignee is allowed; an unassigned paused execution
must be assigned before it can resume.

Do not use the free-form `state` label to identify a pause. Determine
eligibility from lifecycle fields (`started_at`, `completed_at`, `valid`,
`running`) and the parent run's lifecycle. This avoids coupling behavior to
user-supplied pause/resume labels.

Each changed assignment appends one `assigned` snapshot with the new
`assigned_to` and all other state copied from the latest revision. This applies
to both pre-start assignment and paused handoff. Reassigning to the current
assignee remains a no-op and creates no revision. The existing run-then-
execution lock order must serialize assignment with pause, resume, completion,
and run closure. A bulk request remains atomic: reject the whole request if
any selected execution is running or otherwise ineligible.

Starting remains restricted to the assigned user. For a consistent handoff,
resuming a paused execution requires the caller to be its current assignee.
Thus, after handoff, the newly assigned user resumes the work. The original
`started_at` and `started_by` are
preserved; assignment history identifies when responsibility changed.

## API, history, and UI

No new route, request field, database column, or migration was needed. The
existing assignment endpoint accepts one or more execution IDs and an assignee
(including `null`); the backend persists changed assignments as revisions.

The assignment service permits “not running and either not started or
started-and-paused,” while continuing to reject completed, invalid, and
closed-run executions. The resume operation enforces current-assignee
ownership. Existing project permissions and project-membership validation
remain in force.

Assignment controls are exposed for paused executions in the detail dialog,
row-level “REASSIGN TO ME” action, and bulk assignment flow. Running executions
cannot be assigned; users must pause first. After reassignment, the new
assignee is shown while the execution remains paused, and only that assignee
can resume. Backend validation remains authoritative if state changes between
rendering and submission.

Revision history should show the `assigned` snapshot between the pause and
resume revisions, with the assignee change and paused state visible together.
Active-time calculations should remain unchanged: the pause ends the running
interval, assignment adds no active time, and resume starts the next interval.

## Implementation record

- Assignment eligibility, run/execution lock ordering, membership checks,
  no-op behavior, and atomic bulk requests are retained.
- Resume now requires the current assignee; start retains its existing
  assignee check.
- Row-level, detail-dialog, and bulk assignment controls support the eligible
  paused state and reject running executions.
- Assignment history is refreshed after a changed assignment when the history
  panel is open. Active-time aggregation is unchanged: assignment contributes
  no time, and pause/resume revisions continue to delimit active intervals.
- Automated tests were not run as part of this documentation/code task.
