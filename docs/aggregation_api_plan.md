# Execution aggregation API plan

This document defines the first execution aggregation APIs. The scope is
executions only. There is no custom query language, arbitrary filter builder,
dashboard-wide aggregation, or aggregation of unexecuted catalog records.

Runs, projects, clients, categories, users, and statuses are dimensions of
executions. The APIs below return aggregates only for a single requested run
or a single requested project. Both use the current execution/revision model
and the active-time semantics described below.

## Conventions and access control

- Keep the configured API prefix and the existing JSON list-response
  convention. Use read-only `POST .../query` routes.
- Require platform `TEST_EXECUTION_READ` and project-scoped
  `TEST_EXECUTION_READ_SCOPED` for the requested project's run data.
- The run-by-category response exposes category IDs/names and suite context.
  Require the caller to have catalog-read visibility for every referenced
  category. Do not bypass catalog permissions through an execution aggregate.
  If the caller lacks visibility to any catalog content used by that
  aggregation, reject the request rather than returning misleading partial
  execution totals.
- Apply project and catalog visibility before constructing aggregate results.
  An inaccessible or nonexistent requested resource must not be
  distinguishable.
- Use the latest execution revision for current completion and status
  counts. Revisions are snapshots; counting every revision would
  double-count executions.
- Both query endpoints accept optional inclusive `completed_from` and
  `completed_to` calendar dates. Dates are interpreted in UTC. If either bound
  is provided, completion counts and timing include executions whose latest
  `completed_at` falls within the range. `all_execution_count` and current
  status distributions remain all-time snapshots. Timing sums the full
  recorded active intervals for matching completions. With neither bound,
  every metric uses all-time data.
- Keep status counts nested under `status_set_id`. Status names, even if
  identical, are not comparable across different status sets.
- Return durations in seconds. Use fractional seconds where precision is
  available. Return `null` for a time metric whose history is unavailable,
  rather than inventing a value from wall-clock timestamps.

## Endpoints

| Method and path | Purpose |
|---|---|
| `POST /analytics/runs/{run_id}/categories/query` | Aggregate executions in one readable run by catalog category. |
| `POST /analytics/runs/{run_id}/environments/query` | Aggregate executions in one readable run by environment shape and values. |
| `POST /analytics/projects/{project_id}/runs/users/query` | Aggregate executions in one readable project by run, then by assignee. |

These are narrow aggregate endpoints rather than a general query language.
The requested run or project ID and optional completion-date bounds are the
only filters. The frontend defaults to no bounds, which means all time.

## Single-run category aggregation

`POST /analytics/runs/{run_id}/categories/query` returns one row per category
represented by at least one execution in the run. Group by category ID, not
category name: names are unique only within a suite. Include suite ID/name in
the row to make the category understandable in the UI.

## Single-run environment aggregation

`POST /analytics/runs/{run_id}/environments/query` returns one row per distinct
environment configuration represented by executions in the run. Group by both
environment-shape ID and canonicalized environment values, so configurations
from different shapes are never combined. Each row includes all and completed
execution counts, plus current status counts nested under their status-set IDs.
The done count is based on the execution's completion timestamp, not on a
user-defined status label; the frontend can calculate the done percentage from
the done and all execution counts. An unset environment is represented as a
`null` environment and remains separate for each applicable environment shape.

Suggested response (list-wrapped aggregate):

```json
[
  {
    "run_id": 401,
    "run_span_seconds": 5400.0,
    "total_effort_seconds": 9000.0,
    "timing_provisional": false,
    "timing_coverage": {
      "execution_count": 10,
      "usable_execution_count": 9,
      "complete": false,
      "coverage_state": "partial"
    },
    "categories": [
      {
        "category_id": 32,
        "category_name": "Authentication",
        "test_suite_id": 8,
        "test_suite_name": "Web application",
        "done_execution_count": 8,
        "all_execution_count": 10,
        "status_sets": [
          {
            "status_set_id": 7,
            "statuses": [
              {"status_id": 3, "status_name": "Ready", "execution_count": 4},
              {"status_id": 4, "status_name": "Blocked", "execution_count": 3},
              {"status_id": null, "status_name": "unclassified", "execution_count": 1}
            ]
          },
          {
            "status_set_id": 8,
            "statuses": [
              {"status_id": 9, "status_name": "Approved", "execution_count": 2}
            ]
          }
        ]
      }
    }
  }
]
```

Definitions:

- `all_execution_count` counts all execution identities in the category,
  including invalidated executions and their replacement identities. They are
  distinct executions and both count.
- `done_execution_count` counts executions whose latest revision has
  `completed_at` set. When a completion-date bound is supplied, count only
  completions in that range. A status name or `state` label does not determine
  completion.
- `status_sets` counts each execution once under its test-case version's
  status set, using the latest revision's `status_id`. A null status is
  `unclassified` within that set. Do not combine counts from different sets.
  Status counts are current snapshots and include completed and incomplete
  executions regardless of completion-date bounds. Counts may overlap neither
  across sets nor within a set; each execution belongs to exactly one status
  set. Include zero-count statuses only if the response contract explicitly
  requests full status-set definitions; otherwise return observed counts.
- The run-level `run_span_seconds` is the union duration of usable active
  intervals for all executions in the run. Overlaps count once.
- The run-level `total_effort_seconds` is the sum of those intervals per
  execution. Overlaps count once for each execution, so effort may exceed
  span.
- With completion-date bounds, timing metrics include the full recorded active
  intervals for executions completed within the selected range; the intervals
  are not clipped to the date boundaries. Timing coverage describes only
  those selected completion intervals.
- These are run totals, not category-level durations; category rows carry
  completion and status counts only.
- Timing coverage on the run-level summary makes partial or unavailable
  history visible. Category counts and completion/status results remain
  available even if active-time history is not.

If a category has no executions in the run, it is omitted. This API is
execution-rooted and does not enumerate empty categories.

## Single-project run/user aggregation

`POST /analytics/projects/{project_id}/runs/users/query` returns one row for
each run in the project, with per-assignee rows nested under that run. It
includes runs with no assigned execution and uses an empty `users` list for
them.

Suggested response (list-wrapped):

```json
[
  {
    "project_id": 12,
    "run_id": 401,
    "run_name": "Release verification",
    "done_execution_count": 8,
    "all_execution_count": 14,
    "run_span_seconds": 7200.0,
    "total_effort_seconds": 12600.0,
    "timing_provisional": false,
    "timing_coverage": {
      "execution_count": 14,
      "usable_execution_count": 13,
      "complete": false,
      "coverage_state": "partial"
    },
    "users": [
      {
        "user_id": 25,
        "user_name": "Example User",
        "done_execution_count": 5,
        "work_span_seconds": 5400.0,
        "total_effort_seconds": 7200.0,
        "timing_provisional": false,
        "timing_coverage": {
          "execution_count": 6,
          "usable_execution_count": 5,
          "complete": false,
          "coverage_state": "partial"
        }
      }
    ]
  }
]
```

Definitions:

- User grouping means **assignee**, not the user who last edited, completed,
  or resumed an execution. The assignee at start owns the whole execution
  interval history.
- The backend requires an execution to be assigned before it can be started,
  permits only its assignee to start it, and prevents reassignment after
  start. The start revision snapshots that assignee, which is the stable user
  attribution for all active intervals. A frontend may present assignment
  and start as one user action by orchestrating the existing assignment and
  start operations; the aggregation plan does not require new backend
  auto-assignment behavior.
- `done_execution_count` is the number of assigned executions whose latest
  revision has `completed_at` set, or whose latest completion falls within
  the requested date bounds. It is not inferred from status/state.
- `all_execution_count` remains the all-time execution total when date bounds
  are supplied, so the completion count can be compared against the full run
  size.
- User rows and timing metrics include executions completed within the
  selected date range. Without date bounds, they retain all-time behavior.
- A user's `work_span_seconds` is the union of active intervals for that
  user's executions in that run. Overlapping executions assigned to that
  user count once in their span.
- A user's `total_effort_seconds` is the sum of active intervals for that
  user's executions. Concurrent work counts once per execution.
- Run-level span and effort are also returned so the project response gives
  an overall value alongside the user breakdown. Run span is the union across
  all executions; run effort is the sum across all executions. Do not add
  user spans to derive run span: users may have overlapping intervals.
- A run with unassigned executions still includes those executions in
  run-level span/effort and the run timing coverage, but not in a user row.
  Unassigned executions cannot contribute active intervals because the
  backend requires assignment before start.
- Include all project runs, including runs with no executions, using zero
  counts, zero span/effort where timing coverage is complete, and an empty
  `users` list.

## Reconstructing active intervals

An execution revision is a full state snapshot. Its `running` flag describes
the state after that revision; its `created_at` is the timestamp at which
that state takes effect. `state` is descriptive text and must not be used as
a timing signal.

For histories known to include accurate running transitions:

1. The first active interval starts at the `started_at` timestamp on the
   revision that first transitions the execution to `running=true`.
2. A transition from `running=true` to `running=false` ends the interval at
   the transition boundary: pause/invalidation revision `created_at`,
   `completed_at` for completion, or `runs.done_at` for run closure.
3. Each later transition from false to true starts another interval at that
   revision's `created_at`.
4. If the latest revision is still running, its interval is open and extends
   to the aggregate's query time.
5. Clip intervals to the run's active window: no earlier than the run's
   `started_at` and no later than its `done_at` if closed, or query time if
   still open. Discard zero-length, inverted, or otherwise invalid intervals.
6. Merge overlapping or adjacent intervals to calculate a span. Sum
   per-execution interval durations to calculate effort.

This is recorded active time, not verified labor time. A missed pause/resume
affects the measure. An open interval is provisional and should be labeled as
such in the response or UI. A closed run's backend closure operation must
stop executions still marked running at `done_at`, without completing them,
so its active intervals have a final boundary.

The migration that introduces `running` backfills legacy revisions from
start/completion/validity values; it cannot reconstruct pauses that were not
recorded. Do not count a legacy wall-clock `started_at`-to-`completed_at`
duration as active time. The implementation must identify which execution
histories are reliable for interval measurement (for example, by reliably
distinguishing legacy baseline revisions from histories with recorded running
transitions). If this provenance cannot be established, mark the timing
history unavailable rather than assuming it is complete.

## Coverage and response behavior

- `execution_count` is the number of executions in the aggregate group.
- `usable_execution_count` is the number whose interval history is reliable
  enough to contribute timing.
- `complete` is true only when every execution in the group has usable
  timing history. For zero-execution groups, report zero seconds and complete
  coverage.
- `coverage_state` is `complete`, `partial`, or `unavailable`. The unavailable
  state applies to a non-empty group with no usable execution histories.
- When coverage is partial, return the sum/union over usable executions, but
  label the metric partial and include both coverage counts. Do not present a
  partial duration as a complete total.
- When no execution history is usable in a non-empty group, use `null` for
  span and effort, not zero. Zero means known to have no active interval;
  null means the available history cannot establish the value.
- `timing_provisional` is true when an included usable interval is still
  running and has been measured only through the request's query-time cutoff.
- Use a single query-time cutoff per response so all open intervals are
  measured consistently.

## Deferred scope

- The outcome timeline versus historical status snapshots remains deferred;
  neither endpoint needs time-series status analytics.
- Median/percentile effort statistics, date-range filters, saved filters,
  user-defined query language, and aggregations beyond these two response
  shapes are out of scope.
