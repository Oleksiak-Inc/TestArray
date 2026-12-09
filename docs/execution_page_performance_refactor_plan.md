# Execution page performance refactor plan

## Goal

Reduce the time and work needed to make a run execution page usable without
changing the execution wizard's full-detail workflow.

The page currently requests a run with every execution, its latest revision,
visible test-case version data, and status definitions through
`POST /runs/with-executions/query`. It then groups and filters all executions
in the browser. The wizard separately calls `POST /executions/get` when a
specific execution is opened. Most of the version fields returned to the list
are therefore not needed until that wizard request.

This refactor will:

1. Return only execution-row fields from the list query.
2. Load an initial target of about 75 matching executions, without splitting
   an environment group across responses.
3. Load subsequent groups as the user scrolls.
4. Provide whole-run filter options independently of the paged rows.
5. Apply filters only when the user explicitly presses **Apply**.
6. Load analytics only when they are needed, without holding up the list.

The execution wizard continues to use the existing full
`POST /executions/get` response. This plan does not introduce a second
on-demand detail request or move wizard behavior into the list API.

## Implementation status

The backend and frontend flow described here has been implemented. The
execution page now loads a run summary, whole-run filter options/counts, and
compact group-paged rows; it applies row filters on **Apply**, retains one
nearby set of page segments, and uses measured-height placeholders for
off-screen segments whose row data has been evicted. Environment-frame
checkboxes select the complete group; selected IDs persist independently of
loaded row data. Targeted polling refreshes loaded rows and removes rows that
are no longer visible. The existing full run query remains available for
compatibility, and the wizard still loads full details on demand.

The initial implementation uses a 30-second refresh interval with exponential
backoff capped at five minutes after refresh failures. Hidden tabs suspend
polling, and returning to a visible tab requests an immediate access check.
Production interval selection, representative database query plans, payload
and latency measurements, and browser validation of scroll anchoring remain
follow-up acceptance checks. The test checklist below covers the contracts
and frontend interaction flow; database-backed behavior still needs
validation against the project's PostgreSQL test environment.

## Current behavior and dependencies

The execution page:

- Calls `/runs/with-executions/query` for one run and receives all executions
  and their nested test-case version details.
- Uses the executions to construct environment groups in the frontend.
- Filters execution rows in the frontend. The filter dimensions are
  environment values, test-case name, suite, category, and assignee. Additional
  toggles filter to running/ready executions and hide completed executions.
- Uses row data for selection, assignment/start actions, and run progress.
- Opens `ExecutionDetailsDialog`, which independently calls
  `/executions/get` for the selected execution.
- Starts category and environment analytics requests at page load even though
  those aggregations are inside the collapsed **Details** panel.

The existing row implementation therefore needs considerably less data than
the current run response, but whole-run filters and accurate progress cannot
be computed from only the first page of rows.

## Proposed API surface

Keep the run summary request and the wizard details request. Add two
run-scoped execution query endpoints:

| Endpoint | Purpose | Result scope |
|---|---|---|
| `POST /runs/{run_id}/execution-filters/query` | Return the filter options and run-wide progress counts. | All executions the caller may see in this run; option payload contains only filter metadata. |
| `POST /runs/{run_id}/executions/query` | Return compact list rows matching the submitted filters. | One active window of complete environment groups, with bidirectional keyset cursors. |
| `POST /runs/{run_id}/executions/refresh` | Recheck visibility and refresh only currently loaded rows whose revision changed. | IDs in the request only; never scans/returns the whole run. |
| `POST /executions/get` | Load full wizard data for an execution. | One execution, only when opened. |

Both new routes require the existing platform `TEST_EXECUTION_READ` gate and
the same project-scoped execution-read authorization used by the current run
query. They must validate run visibility on every request. They must not
require `TEST_CATALOG_READ` or `TEST_CATALOG_READ_SCOPED` to return content
attached to an execution: test-case version content is part of the execution
representation, not an invitation to browse the wider catalog. Derive the
caller identity from the validated session for authorization and any
caller-relative filter semantics; never accept a caller/user ID as a
substitute for session identity. Cursor data must never act as authorization.

The existing execution read path is intended to follow this same policy:
`POST /runs/with-executions/query` and `POST /executions/get` should return
the linked version content when the caller can read the execution, even if
they lack catalog-read permission. Align their implementation with the
documented policy as part of this work if current service filtering omits
that content for such a caller.

The current `POST /runs/with-executions/query` can remain temporarily for
compatibility with external API consumers, but the frontend must stop using
it. Check consumers before deprecating or removing it. Do not silently change
its existing response shape during this refactor.

### Filter options response

Return one compact response for the run, for example:

```json
[
  {
    "run_id": 42,
    "total_execution_count": 360,
    "completed_execution_count": 211,
    "environments": [
      {
        "group_id": "opaque-environment-group-id",
        "environment_shape_id": 7,
        "environment_shape": {"properties": {}},
        "environment": {"region": "west"},
        "label": "region: west",
        "execution_count": 24
      }
    ],
    "suites": [{"id": 3, "name": "Payments"}],
    "categories": [{"id": 8, "name": "Refunds", "suite_id": 3}],
    "assignees": [
      {"id": 12, "label": "Alex User", "email": "alex@example.test"},
      {"id": null, "label": "UNASSIGNED", "email": null}
    ]
  }
]
```

The precise response envelope should follow the repository's existing
list-wrapped API convention. Environment options use an opaque server-issued
group ID so the client does not need to recreate the backend's JSON identity
rules. Option IDs for suites and categories should be stable database IDs,
not display names. Assignee options include the unassigned value.

Return only fields required to populate controls and display environment
labels. Do not include test-case descriptions, steps, expected results,
statuses, revision history, or attachment metadata. Test-case name remains a
text-search input; it does not need a full list of case records to populate a
dropdown.

The response's run-wide total and completed counts keep the progress display
accurate while rows are paged. Counts must use each execution's latest
revision, consistent with the current page.

List all filter options for the run. Do not cross-filter, dim, or disable
options based on other draft selections. Regex inputs used to find options
operate only in the frontend option controls; they are not row filters and
must not be included in API requests. Test-case name remains a separate
case-insensitive literal substring filter on execution rows.

### Compact execution page response

`POST /runs/{run_id}/executions/query` accepts the applied filter values,
target page size, and an optional cursor. A conceptual request:

```json
{
  "filters": {
    "environment_group_ids": ["opaque-environment-group-id"],
    "suite_ids": [3],
    "category_ids": [8],
    "assignee_ids": [12],
    "include_unassigned": false,
    "test_case_search": "refund",
    "execution_state": "all"
  },
  "target_size": 75,
  "cursor": null
}
```

`execution_state` is one of `done`, `all`, `not_done`, `ready`, or `running`.
`ready` is caller-relative and includes unstarted valid executions assigned
to the caller in an open, started run. `running` includes all executions
currently marked running. The service derives the caller from the validated
session; no caller-supplied user ID is accepted.

The compact row should include only fields used to render/group/filter the
list and determine row actions:

- Execution identity: `id`, `run_id`, `test_case_version_id`.
- Environment grouping/display: `environment_shape_id`, the environment
  shape properties needed for environment-field preferences, and the current
  revision's `environment`.
- Row labels/filtering: test-case version name, suite ID/name, and category
  ID/name. The case ID may be included if useful for stable links or labels.
- Assignee filter/display: `assigned_to`, assignee first/last name, and email.
- Lifecycle/actions: `valid`, `started_at`, `completed_at`, `running`, and
  `state`.
- Synchronization token: latest `revision_number`, used only to detect newer
  revisions during targeted refresh. Do not include revision actor or
  timestamp solely for list display.

Do not include fields used only by the wizard, such as test-case description,
steps, expected result, status definitions, version lineage, attachment
metadata, creator emails, or revision actor/timestamp. `status_id` is not
currently used by list filtering or its visible row controls and should also
be omitted unless a verified list feature needs it. `revision_number` is the
sole list synchronization token exception; it is not presentation data.

The response should include the minimal run summary needed for page state
when useful, the returned rows, next and previous cursors (null at the
respective boundary), direction/has-more metadata, and the number of rows
returned. A total filtered count is optional: do not add a costly count query
solely for a label if the UI can report the active window and whether more
groups are available.

### Environment-group pagination

The page target is a **target row count**, not a maximum. An environment
group is identified by the same logical fields as the current frontend
`environmentKey`: environment-shape identity plus canonical environment JSON.
The backend must define canonicalization once and use it for grouping,
filter-option IDs, equality, ordering, and cursor continuation.

For each page:

1. Apply run visibility and all submitted filters before grouping.
2. Find groups after the cursor in a deterministic order, with the matching
   execution count for each group.
3. Add complete groups until the cumulative row count reaches or exceeds the
   target size (default 75).
4. If the first eligible group alone exceeds the target, return that whole
   group. Never split one group between pages.
5. Fetch and serialize compact rows for the selected groups only.
6. Return a cursor positioned after the last complete group returned.

This permits a response larger than 100 when a single environment group is
large. The API should impose a reasonable maximum number of groups/rows only
as an operational safety limit; if that safety limit would split a group,
return the whole group or report an explicit limit error rather than silently
breaking the grouping guarantee.

Use keyset pagination over stable group sort keys, not a row offset. Support
both next-window and previous-window navigation so the frontend can bound its
row memory while retaining normal scroll-back behavior. The cursor should
bind the run ID, canonical filter fingerprint, ordering version, direction,
and boundary group key. Reject a cursor used with a different run, ordering,
direction, or filter set. Re-check authorization on every page. An opaque,
integrity-protected cursor is preferred; it is a continuation token, not a
permission token.

Ordering must be deterministic across requests. A recommended order is
environment-shape ID (with a defined null position), canonical environment
JSON, then stable row ordering within each group (case name, then execution
ID). The frontend must preserve the server's group order across appended
windows in both directions. This may differ slightly from the current display-label ordering; if
the exact current order is important, specify and implement it as a stable
sort key rather than relying on localized display labels or hidden-field
preferences.

Concurrent edits can change an execution's environment and therefore move
it between groups. Ordinary assignment/start/completion changes do not move
groups. The UI should replace a changed loaded row in place, regroup the
currently loaded window if its environment identity changed, and de-duplicate
execution IDs defensively. Do not reload all queried rows just because a
loaded row changed. If an updated row no longer matches the applied filter,
remove it from the displayed result; refreshing the viewport or loading later
groups can fill the gap without reloading the full run. A page refresh or a
new filter application starts a new query.

### Targeted refresh and visibility polling

The frontend stores page segments in cursor order. Each loaded segment has
compact row objects; when it is far outside the viewport, release those row
objects but retain its execution IDs, cursor metadata, and measured height in
a placeholder. Keep adjacent page rows rendered while fetching and appending
or prepending the next complete environment groups. Rehydrate a placeholder
when it approaches the viewport, before its rows are needed. Apply the same
behavior in both scroll directions and preserve scroll anchoring when pages
are prepended or replaced. A complete environment group can make a page
larger than the target of 75 rows.

Add a lightweight refresh request for only the IDs currently retained in
memory. For each requested ID, the client sends the last known revision
number. The server revalidates the run and caller's execution-read access,
then returns:

- The IDs still visible to this caller in this run.
- A compact refreshed row only for visible IDs whose latest revision number
  differs from the submitted value.

The request is bounded to the active in-memory window (including any
environment-group overflow); reject oversized batches or split them into
bounded requests. The server derives the caller from the validated session,
checks every requested execution belongs to the path's run, and applies
`TEST_EXECUTION_READ` plus `TEST_EXECUTION_READ_SCOPED`. Never trust a client
identity or a previous response as authorization. An ID that is missing or
no longer visible is omitted from the visible-ID list; the client removes
that row without needing to distinguish deletion from access revocation. If
the caller can no longer read the run at all, return the ordinary
authorization/not-found response and have the client clear the run data.
Already delivered row data cannot be recalled: an individual revocation is
reflected on the next successful poll (or earlier API response), so the
configured poll interval is also the normal upper bound on stale display
time. Repeated failed polls extend that interval and must produce a visible
stale-data/error state rather than silently implying access was revalidated.

On each poll, replace returned rows in place, remove rows no longer visible,
and locally re-evaluate the applied filters. Remove rows that no longer
match; do not reload the entire run. If a changed row moves environment
groups, regroup only the retained window and de-duplicate by execution ID.
The list is a live, eventually consistent view, not a database snapshot:
unloaded rows are not monitored, rows can change between page requests, and
group membership can change while scrolling. Re-querying a previous or next
window always rechecks authorization.

Polling must not compete with user activity or accumulate overlapping work:

- Poll only while the page is active and the document is visible.
- Allow one refresh request per run at a time; skip ticks while it is pending.
- Use a configurable interval, start conservatively, and choose the final
  interval after measuring database and request-logger load.
- Back off after failures, surface persistent errors, and resume with a
  fresh authorization check when the page becomes visible again.
- Refresh the current window after the user's wizard save/action completes,
  using the same targeted API, rather than refetching all rows.
- Keep the selected wizard execution and its full dialog state independent
  from the row window. A poll or filter change that removes its row must not
  close the open wizard. The wizard response remains authoritative for its
  fields; only compact list fields are copied back to a visible row.

Filter options and whole-run counts are a snapshot from their own response;
the targeted row poll does not keep options or counts synchronized for
unloaded executions. Refresh filter options when the user explicitly
refreshes the page/options or begins a new applied query. If the product
requires live facet/count updates, measure a separate lower-frequency
options refresh before adding it. Record options cardinality/response bytes,
first-page bytes, refresh request latency/bytes, poll frequency, and database
load during the measurement phase.

## Backend implementation plan

### 1. Define request and response schemas

Add separate Pydantic schemas for:

- Filter options query and response.
- Suite/category/assignee/environment option records.
- Applied list filters, including explicit null/unassigned semantics.
- Compact execution rows.
- Group-paged query request and response, including cursor and target size.

Validate page size bounds, list lengths, positive IDs, mutually consistent
unassigned/assignee options, and cursor size/format. Reject unknown filter
fields. Define whether empty filter arrays mean “no restriction” or “match
nothing”; use one convention consistently. Recommended: absent/null means
unrestricted, a non-empty array means selected values, and an explicitly
empty selection is normalized to unrestricted by the frontend before submit.

### 2. Share latest-revision and access-scoping logic

Extract or reuse a service helper that:

- Verifies the run exists and is visible under project-scoped execution-read
  permission.
- Selects each execution's latest revision once.
- Returns the linked test-case-version content and labels under the
  execution-read permission, without requiring catalog-read permission.

All new response fields must follow the documented execution visibility rule:
`TEST_EXECUTION_READ` plus `TEST_EXECUTION_READ_SCOPED` authorizes the full
execution representation, including its linked version's name, suite,
category, and environment-shape content. It does not authorize unrelated
catalog queries or records. Do not add a `TEST_CATALOG_READ` gate to the new
list/filter/refresh routes. Check and align the existing full-run and
single-execution read services if they still suppress linked version content
when the caller lacks catalog-read permission.

### 3. Implement filter options with narrow projections

Use narrow SQL projections and distinct/grouped queries for environment
groups, suites, categories, and assignees. Avoid loading ORM object graphs,
all test-case version fields, and status definitions. Compute total and
completed run counts from latest revisions with SQL aggregation. Ensure
empty runs return valid empty option arrays and zero counts.

Check query plans and indexes for run ID, execution-to-version, category and
suite joins, and latest revision lookup. Do not add indexes based only on
assumption; confirm with representative query plans.

### 4. Implement filtered group pages

Build the row query from the same access-scoped latest-revision relation.
Apply filters in the database before selecting page groups. Query group keys
and counts first, determine the complete set of groups for the target, then
load compact row projections for those groups. Do not materialize every
execution and version into Python to find the page boundary.

Return every matching execution in each selected environment group. Ensure
count selection and row retrieval use identical filter predicates and
visibility rules. Add deterministic ordering for groups and rows. Validate
cursor/run/filter binding and return explicit validation errors for malformed
or stale tokens.

### 5. Preserve the existing detail path

Keep `POST /executions/get` and its full `ExecutionGetResponse` for the
wizard. The execution dialog should continue requesting details only when
opened. Make sure the compact list row retains enough information for the
dialog's immediate header/loading state; once the detail response arrives,
continue using it as the authoritative source for editable fields.

Retain `/runs/with-executions/query` during migration unless repository-wide
consumer discovery confirms it has no external clients. Mark it as legacy in
API documentation after the frontend stops using it; decide separately when
to deprecate/remove it.

## Frontend implementation plan

### 1. Separate page state by responsibility

Replace the assumption that `run.executions` contains the entire run with
explicit state:

- Run summary and project header.
- Filter option data and its loading/error state.
- Draft filter state, edited in the filter panel.
- Applied filter state, used by all row queries.
- One ordered active window of environment groups/compact rows, targeting
  about 75 executions with whole-group overflow permitted.
- Previous/next cursors and lightweight window boundary/scroll metadata;
  do not retain all fetched row objects in memory.
- Initial-window loading, direction-specific page loading, and pagination
  errors.
- Refresh timer/in-flight state for the currently retained execution IDs.
- Whole-run summary counts for progress.
- Separate category/environment analytics state.

Keep execution wizard detail state inside the existing dialog. Do not merge
wizard-only data into the paged list cache.

### 2. Load the page without waiting on analytics

For a valid run ID, start the run-summary request, filter-options request,
and initial compact-row request concurrently where possible. Render the run
header and loading placeholders immediately. Show the first complete row
groups as soon as the first page arrives; do not wait for later pages or
analytics.

Use the filter-options response for accurate total/completed progress counts.
Do not derive run progress from the number of loaded rows. If the run summary
or filter options fail, show a clear error and a retry path rather than
presenting partial counts as complete.

The project name may continue to be loaded from `/projects/query`; avoid
making the first row request wait for that lookup.

### 3. Make filter controls draft/apply based

Maintain draft and applied filters separately:

- Editing a control only updates draft state.
- **Apply** normalizes the draft, copies it to applied state, resets loaded
  rows and cursor, scrolls the list to the top, and requests the first page.
- **Clear** clears the draft and applies the unfiltered query (or clearly
  requires a subsequent Apply; recommended behavior is clear-and-apply).
- While an applied query is loading, keep the previous results visible with
  an updating indicator or replace them with a clear loading state; never
  label stale rows as matching the new filters.
- If an Apply occurs while a request is in flight, ignore or cancel the old
  response. Use request-generation checks even if fetch cancellation is
  available.
- Infinite-scroll requests always use the current applied filter snapshot and
  its cursor. Draft edits must not affect already-applied pagination.

The filter-options endpoint supplies complete whole-run options. Keep option
search local to each control; selected values change only draft filter state
and affect execution rows only after **Apply**. Remove the current
“available/unavailable” facet state; all options remain available while
draft filters are edited.

### 4. Keep option search separate from row filtering

Preserve regex search in filter-option controls (environment, suite,
category, and assignee options) so users can quickly find values. Compile and
apply these expressions only in the frontend against option labels/values.
They must not filter execution rows, affect pagination, or be sent to the
backend. Invalid expressions should keep the existing visible validation
feedback and should not change the selected options or applied rows.
The current UI may also apply some regex inputs to execution rows; stop that
behavior as part of this refactor.

The test-case-name control is not an option-list search: retain it as a
case-insensitive literal substring filter on execution rows. Escape SQL
wildcard characters (`%`, `_`, and the escape character) so they are treated
literally. Do not interpret that input as a regular expression.

### 5. Load rows on scroll

Place `IntersectionObserver` sentinels before and after the retained page
segments. When an adjacent sentinel enters the prefetch threshold:

- Request the next window only if `hasMore` and no page request is active.
- Append/prepend complete groups in server order; de-duplicate by execution
  ID.
- Keep each segment's measured height and render a same-height placeholder
  after releasing its row data.
- Rehydrate placeholder data before it approaches the viewport; do not remove
  its physical vertical space while fetching.
- Show an explicit retry control if a later page fails.
- Stop observing when exhausted, filtered, or the page unmounts.

Start the next/previous page request well before the corresponding edge, and
rehydrate evicted segments before they become visible. Do not fetch every
page immediately. On Apply, Clear, run ID change, or invalidated cursor, reset
the segment history and scroll position. Because bounding row memory requires
discarding off-window row data, placeholders and scroll anchoring are part of
the design.

### 6. Preserve list actions and selection semantics

Update the loaded compact row cache for assignment, start, completion, and
other list-visible state changes. Keep only nearby page-segment row data in
memory; retain selected execution IDs separately while segment rows are
unloaded. Clear selection when the run or applied filter set changes to avoid
acting on a hidden/stale result set. All bulk mutations
must revalidate every selected ID's access, project membership, lifecycle,
and eligibility on the server at action time.

Do not provide a page-wide “select all” control. Each environment frame has
a checkbox that selects or clears all execution IDs in that complete frame.
Keep explicitly selected IDs separately from the loaded row cache, so
selection remains checked when a segment is replaced by a placeholder and
when it is rehydrated. Show the total selected count independently of loaded
rows and provide a clear-selection action. Bulk assign operates on selected
IDs. CSV export uses selected IDs when any are selected and otherwise exports
every accessible execution in the current run; the server revalidates access
in both modes. An environment group's complete rows are never split between
pages, so its frame checkbox can represent the complete group.

For start/assign mutations and wizard saves, refresh only the affected
currently loaded IDs through the targeted refresh API, then swap returned
compact rows in place. Do not reload the full run. If a refreshed row no
longer matches the applied filter or is no longer visible, remove it from the
loaded result and clear its selection. Selection for rows released only due
to scrolling remains intact; server validation remains authoritative.

### 7. Lazy-load analytics

Do not request the category and environment analytics at initial page load
when their panel is collapsed. Request them when **Details** is opened, cache
successful results for that run, and keep the existing retry/error states.
Avoid repeated requests when the panel is toggled closed/open.
These analytics routes currently require `TEST_CATALOG_READ` in addition to
execution read. A caller who can read executions but lacks catalog-read
permission must still be able to use the execution list and wizard; show a
specific unavailable state or omit the analytics panel without repeated
retry prompts.

The timing summary currently comes from the category analytics response and
is visible outside the collapsed panel. Render the list and progress first,
then load that timing summary in the background without blocking rows. Defer
the separate category/environment breakdown until **Details** opens.

### 8. Bound row memory and DOM growth

Keep only a small number of nearby page segments hydrated. Evicted segments
retain measured-height placeholders and cursor/ID metadata, not execution row
objects. Rehydrate pages ahead of the viewport in both directions. Preserve
keyboard navigation, focus, frame-level selection, scroll anchoring, and
environment-group presentation. Measure representative medium and large runs
to tune the retained-segment count and prefetch margin; do not retain all
previous row objects as the fallback.

## Automated test coverage

Add backend contract and service tests alongside implementation:

- Verify each new route is registered, requires execution-read authorization,
  derives user identity from the validated session, and rejects caller-supplied
  identity fields.
- Verify filter options/counts cover the authorized run without returning
  wizard-only fields, including for an empty run.
- Verify literal case-name filtering, caller-specific running/ready behavior,
  complete environment groups, cursor binding/rejection, and both paging
  directions.
- Verify targeted refresh reports changed visible rows, omits inaccessible
  IDs, rejects cross-run IDs/oversized batches, and never requires a whole-run
  reload.
- Preserve the existing full run and wizard response contracts.

Add frontend tests for:

- Compact initial query flow and independent filter options; ensure analytics
  do not block initial rows and environment analytics wait for **Details**.
- Draft versus applied filters, including Apply/Clear and regex searches that
  narrow option lists only; test-case-name matching is literal.
- Window replacement and scroll-back behavior, group-boundary preservation,
  bounded retained rows, and refresh/poll behavior.
- Wizard state remaining open and authoritative when rows are refreshed,
  filtered out, or evicted from the active window.

Use the existing Python `unittest` and frontend Jest runners. Tests should use
the repository's service/API test patterns and deterministic mocked timers or
database fixtures; do not make test success depend on live polling intervals.

## Migration and delivery sequence

1. Implement the agreed filter semantics: regex is only for local option
   search; test-case-name matching is a literal row filter; show all options
   without dynamic availability. Load the timing summary in the background
   after rows begin rendering.
2. Resolve and align execution-content visibility on current read APIs, then
   define compact schemas, session-derived filter behavior, and cursor/filter
   validation without changing the old full endpoint's response shape.
3. Implement and manually validate filter options, whole-run counts, access
   checks, and empty-run behavior. Document that options/counts are a
   point-in-time view and are not continuously refreshed by row polling.
4. Implement the filtered compact-row query and complete-group bidirectional
   keyset paging. Validate group overflow, exact-target boundaries, no-split
   behavior, filter-bound cursor rejection, and page-boundary behavior.
5. Implement targeted refresh for the active window. Validate newer-revision
   replacement, inaccessible/deleted row removal, whole-run access loss,
   oversized request handling, and refresh after wizard updates.
6. Migrate the execution page to compact rows, draft/apply filters,
   bidirectional segment scrolling and frame-level selection semantics.
   Keep only nearby page-segment row data in memory.
7. Keep wizard state independent of the row window and wizard opening on
   `/executions/get`; verify all wizard fields still load and list-visible
   fields are refreshed without refetching the full run.
8. Add low-overhead periodic polling for the active window, with a conservative
   30-second initial interval, hidden-tab suspension, overlap prevention, and
   exponential failure backoff. Calibrate the interval and cost during
   measurement.
9. Defer analytics requests according to the agreed timing-summary behavior;
   handle `403` from analytics endpoints that additionally require
   `TEST_CATALOG_READ` without breaking execution-list access.
10. Update API reference, execution architecture, frontend flow, and latency
    review documentation. Mark `/runs/with-executions/query` as legacy if it
    is no longer used internally.
11. Measure representative runs before and after: response bytes for
    options/first window/refresh, server duration, browser-observed request
    duration including logging acknowledgement, time to header, time to first
    row, time to usable filters, browser parse/render time, request count
    before first content, memory/DOM size across scroll windows, and database
    plus logger load at the candidate polling interval.

## Acceptance criteria

- The first response targets 75 matching rows but returns complete
  environment groups, including a group larger than the target.
- The frontend retains only nearby page-segment rows in memory; distant
  segment rows are evicted while measured-height placeholders remain.
- Next/previous pages are appended/prepended before the user reaches an edge,
  and evicted segments rehydrate before entering the viewport.
- The first visible groups render without waiting for later pages or
  analytics.
- Filter options and run-wide completion counts describe the whole run, not
  only loaded rows.
- Applied filters are evaluated server-side and remain identical for every
  page in that result set.
- Changing draft filters does not change current rows; Apply starts a new
  result set and Clear applies the unfiltered set.
- Cursor continuation cannot split environment groups, duplicate rows, or be
  reused with a different run/filter set or direction; previous and next
  windows work while preserving scroll position.
- Filter options and compact execution content require execution-read
  permissions only; linked test-case-version content is available without a
  separate catalog-read grant, while unrelated catalog queries remain gated.
- The `ready` execution-state predicate uses caller identity derived from the
  session, never a caller-supplied user ID.
- Targeted refresh rechecks access for every retained ID, returns only changed
  compact rows, and removes IDs no longer visible. It does not reload the
  entire run.
- A refresh that removes or updates the selected row does not discard the
  open wizard state.
- The list response contains no wizard-only fields; opening a row still loads
  the complete wizard through `/executions/get`.
- Row actions, selection, bulk operations, progress, empty states, errors,
  and retries remain accurate with partial row loading.
- Hidden analytics do not delay initial rows and are fetched according to the
  chosen lazy-loading behavior.
- Representative measurements show the change improves first-row latency
  and initial payload size without unacceptable query or scroll costs.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Filter options or linked execution content conflict with catalog permissions. | Treat linked test-case-version content as part of execution-read authorization; do not require catalog-read permission for the associated snapshot. Continue to require catalog permissions for unrelated catalog endpoints. |
| JSON environment identity differs between frontend and PostgreSQL. | Make the server authoritative for canonical group IDs and return those IDs in both options and rows. |
| A large environment group exceeds the expected payload. | Treat 75 as a target; monitor oversized groups and document the no-split tradeoff. |
| Filter or membership changes make a cursor inconsistent. | Bind cursors to run and normalized filters; reset pagination after filter or grouping changes. |
| Regex option search accidentally filters rows or reaches the backend. | Keep regex state local to option controls; send only selected IDs/values and the literal test-case-name row filter. |
| Users expect Select All to include unloaded matches. | Remove page-wide Select All; provide a checkbox for each complete environment frame and preserve its selected execution IDs while row data is unloaded. |
| Rows update while a user is scrolling or the viewer loses access. | Poll only active-window IDs, recheck authorization, replace changed compact rows in place, remove inaccessible rows, and accept documented eventual consistency between refreshes. |
| Polling creates avoidable backend/logger load. | Bound each request to the active window, prevent overlapping polls, suspend while hidden, back off on failure, and choose the interval from measured load. |
| Bounded row memory disrupts scroll position or selection. | Use bidirectional group cursors, measured-height page placeholders, prefetch/rehydration before viewport edges, and selected-ID state independent of loaded rows. |
| Fewer returned fields break wizard rendering. | Keep `/executions/get` as the wizard source of truth and retain only the small set needed for its loading/header state in list rows. |
| The new API adds query complexity or a second call. | Use narrow SQL projections, shared latest-revision/access helpers, grouped counts, and representative query-plan/latency measurement. |
