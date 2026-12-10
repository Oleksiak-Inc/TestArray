# Frontend flow design

This document describes the frontend's MVP information architecture and
primary user flows. It combines implemented behavior with UX guidance and
design intent; normative phrases such as “should” do not by themselves mean
that a behavior is implemented.

As of 2026-12-05, the frontend implements authentication, client/project and
membership screens, platform user/group administration, catalog browsing and
editing, run setup, and execution work including completion and revision
history. Dashboard charts remain placeholders. This document's route table
and explicit implementation notes are the status reference; use the backend
domain architecture documents for authoritative API and permission behavior.

Backend behavior is defined in
[Test execution architecture](../architecture_test_execution.md),
[Test catalog architecture](../architecture_test_catalog.md),
[Identity architecture](../architecture_identity.md), and
[Security architecture](../architecture_security.md). The frontend must use
those APIs and permissions as the source of truth; it must not treat a
visible control or cached client state as authorization.

## Product goals

The MVP frontend should let an authenticated user:

1. Find a run they can access or start a new one.
2. Select visible test-case versions and provide valid environment data.
3. Execute cases in a run, record results/statuses, and attach evidence.
4. Understand when an operation is unavailable because of run lifecycle or
   permissions.
5. Register, log in, and log out without exposing session secrets to
   JavaScript.

The dashboard should answer: **“What can I do next?”** It should not be an
analytics dashboard.

## Route and session behavior

The session is represented by the backend's HTTP-only `session_secret`
cookie. The frontend sends requests with credentials enabled and does not
read, store, or construct a bearer token.

On application startup, call `GET /sessions/current` once and use its
one-element response to establish the initial auth state:

- While checking, show a small loading state rather than rendering protected
  content or briefly flashing the login page.
- If the request returns a valid session, route to the home page.
- If the request returns an invalid/missing session or an expected
  unauthorized response, route to login.
- If the API cannot be reached, show an explicit connection error with a
  retry action; do not silently present an unreachable backend as an ordinary
  signed-out session.

Route rules:

| Route | Signed out | Signed in |
|---|---|---|
| `/login` | Show login | Redirect to `/` |
| `/register` | Show registration | Redirect to `/` |
| `/registration-success` | Show approval notice | Redirect to `/` |
| `/` | Redirect to `/login` | Redirect to `/dashboard` |
| `/dashboard` | Redirect to `/login` | Show dashboard |
| `/admin` | Redirect to `/login` | Show Admin landing page |
| `/admin/users` | Redirect to `/login` | Show platform users |
| `/admin/users/:userId/groups` | Redirect to `/login` | Edit a user's platform groups |
| `/runs/:runId` | Redirect to `/login` | Show the run's executions |
| `/projects/clients` | Redirect to `/login` | Show available clients |
| `/clients/:clientId` | Redirect to `/login` | Show the client's projects |
| `/clients/:clientId/edit` | Redirect to `/login` | Edit a client |
| `/clients/new` | Redirect to `/login` | Create a client and its first project |
| `/projects/new/:clientId` | Redirect to `/login` | Create a project for a client |
| `/projects/:projectId` | Redirect to `/login` | Show the project's runs |
| `/projects/:projectId/runs/new` | Redirect to `/login` | Create a run for the project |
| `/projects/:projectId/runs/:runId/edit` | Redirect to `/login` | Edit an open run |
| `/projects/:projectId/members` | Redirect to `/login` | Manage project members |
| `/test-catalog` | Redirect to `/login` | Show visible test suites |
| `/test-catalog/create` | Redirect to `/login` | Create an empty suite |
| Unknown route | Redirect to `/login` | Redirect to `/dashboard` |

After login succeeds, update the in-memory auth state and navigate to `/`.
After logout, call `POST /auth/logout`, clear the in-memory auth state, and
navigate to `/login`. The browser's HTTP-only cookie is cleared by the
backend. If logout cannot reach the backend, still clear local authenticated
state and show a useful message; note that the server session may remain
active until it expires, so the client must verify session state on the next
page load rather than claiming revocation succeeded.

If an authenticated API request returns `401` because the session secret is
missing or invalid, clear in-memory auth state so the signed-out route rules
redirect to `/login`. Do not treat other `401` responses (such as rejected
login credentials) or network errors as proof that an active session expired.

Do not treat every network error as proof that a session is invalid. A
connection failure is operationally different from a `401` response.

## Login and registration

### Login

The login screen contains email and password fields, an explicit submit
button, an inline error area, and a link to registration. Submit one JSON
object to `POST /auth/login` with `email` and `password`. On success, the
backend sets the session cookie and returns a one-element list of session
metadata. The frontend must not expect a token in the response body.

Show a generic credential error for a rejected login, including inactive
accounts, so the UI does not disclose account status. Show a distinct
connection error when the API cannot be reached. Prevent duplicate form
submissions while a request is pending.

### Registration

The registration screen collects first name, last name, email, password, and
password confirmation. Validate matching passwords in the browser, then send
`first_name`, `last_name`, `email`, and `password` to `POST /users/register`.
On success, navigate to `/registration-success` and explain that account
activation is required before login. Surface duplicate-email and validation
errors inline; do not log submitted credentials or password data.

Self-registration does not automatically grant project membership or
execution/catalog permissions. The UI should not imply that registration
alone makes test data available.

## Home page

The home page combines a compact dashboard with a directly usable list of
active runs. The dashboard gives an at-a-glance orientation and prominent
actions; the active-runs table is the primary work surface. This is not a
charts-first analytics page.

### Layout

Use an application header with a slide-in left navigation pane and a content
area. The pane is open by default after authentication. Put the menu icon at
the far-left of the header, followed immediately by the linked application
name; keep the icon stationary when the pane opens and closes. The icon
changes to indicate the current menu state. The pane's navigation options
start at its top-left. The pane contains `HOME`, expandable
`PROJECTS`, projects grouped under client labels, and `TEST CATALOG`. Project
groups come from the authenticated user's visible project query; show
`No projects available` when that query succeeds with no results. Clicking a
client label opens `/clients/:clientId`, which lists that client's projects;
clicking a project opens `/projects/:projectId`. An ellipsis action beside `PROJECTS`
opens `VIEW CLIENTS`, which navigates to `/projects/clients`.
The pane's bottom account row is separated by a short, low-contrast divider.
It contains a circular initials placeholder, a user label, and an upward
caret. Activating it opens a drop-up with `ACCOUNT`, `PREFERENCES`, and
`HELP` placeholders, followed by another divider and the working `LOG OUT`
action.

The pane should slide in quickly without rounding its edges. The toggle
remains visible while the pane is closed. When open, the pane shifts the
content on wide screens; on narrow screens it overlays the content.

The `/projects/clients` page lists clients from `POST /clients/query`; each row has a `+` action
that opens project creation for that client. The selected client is fixed in
that form rather than selected again. Submitting a project name uses
`POST /projects` with the selected `client_id`; the backend applies
`CLIENT_PROJECT_READ` to client queries and `PROJECT_WRITE` to project
creation, and assigns the creator role. On success, return home and include
the created project in the navigation tree.

The client-selection page also has a `+ ADD CLIENT` action. Its form requires
a client name and creates its first project in the same `POST /clients`
transaction. The first project name defaults to `[Client] Workspace`; a
checkbox enables editing that name. Disable each create form's submit action
until its required name has at least one non-whitespace character. Before
either create request, show a confirmation dialog describing the client and/or
project being created. The backend creates the client, its first project, and
the creator membership in one transaction; the interface must not offer a
client-only creation operation. On success, navigate to the new client detail
page and show its newly created project. Show API errors in the forms and
never substitute dummy clients or projects.

Each client group in the side menu has a clickable label and a square edit
icon. The label opens its client detail page, listing projects for that
client; each project opens its existing project/runs page. The edit icon
opens an authenticated client edit page. Load the selected visible client with
`POST /clients/query` using its ID, then save updates with
`PUT /clients/{client_id}` and `{ "id": client_id, "name": updatedName }`.
The path and body IDs must match. The backend requires `CLIENT_WRITE` and
returns a list containing the updated client; update the displayed client
name in the project tree after success.

Each project row has a hidden-until-row-hover member-management icon. It opens
an authenticated project members page. Show members from
`POST /project-memberships/query`, and add one with `POST /project-memberships`
using the selected project, user, and role IDs. The add-member form searches
active accounts by email prefix with the paginated
`GET /users/search?email_prefix=...` endpoint. The membership query already
returns member names, emails, and role names; it does not need separate user
or role lookups to display the roster.

Predefined role choices come from `POST /project-roles/query` and are paged
in the add/edit pane. Existing members are grouped by user, with their roles
shown together. The role editor starts with the member's current roles and
saves the complete selection with `PUT /project-memberships/roles`; removing
all selected roles removes that user's project memberships. Both adding and
editing require platform and project-scoped member-write permission. Surface
authorization and API errors instead of falling back to unscoped data.

The project page queries all accessible runs for that project through
`POST /runs/query`, paging with the endpoint's maximum page size. Runs are
ordered by creation date descending, with active runs first when creation
timestamps match. An active run has a start timestamp at or before the
current time and no run-closure timestamp. Show a green indicator for active,
grey for closed, and an empty outlined circle for not-yet-active runs.
Each row has a placeholder view action and a start action for runs that are
not yet active; active runs instead have a stop action. Start and stop use
`POST /runs/{run_id}/start` and `POST /runs/{run_id}/done` respectively.
Completed runs have no start/stop action. The `+ CREATE` control is currently
a placeholder.

Within the content area, keep a fixed, readable hierarchy:

```text
+--------------------------------------------------------------------------+
| TESTARRAY [ SIDEBAR ICON ]                                               |
+--------------------------------------------------------------------------+
| HOME                                                                     |
|                                                                          |
| +----------------------+ +----------------------+ +-------------------+ |
| | RUN ACTIVITY         | | EXECUTION OUTCOMES   | | PROJECT SUMMARY   | |
| |                      | |                      | |                   | |
| |   CHART AREA RESERVED| |   CHART AREA RESERVED| |CHART AREA RESERVED| |
| +----------------------+ +----------------------+ +-------------------+ |
|                                                                          |
| CURRENT WORK                            ACTIVE RUNS / LOADED PAGE: 02    |
| +----------------------------------------------------------------------+ |
| | RUN             PROJECT ID   STATE         STARTED             ACTION| |
| |-----------------+------------+-------------+-------------------+-----| |
| | Compatibility A | 7          | IN PROGRESS | 2026-11-25 14:32  |[OPEN RUN]|
| | Release smoke   | 9          | IN PROGRESS | 2026-11-25 13:06  |[OPEN RUN]|
| +----------------------------------------------------------------------+ |
+--------------------------------------------------------------------------+
```

The diagram establishes relative placement, not final dimensions or data:

1. **Application header:** menu toggle and product name.
2. **Page heading:** label the page `HOME`.
3. **Dashboard/chart area:** reserve a row of compact, rectangular chart
   panels immediately below the heading. The panels are intentionally blank
   until aggregation endpoints and metric definitions exist. Keep their
   titles and borders, but do not display fabricated values or drawn sample
   charts.
4. **Active-runs table:** a labelled section below the reserved chart panels.
   Show active runs by default. Include an explicit `OPEN RUN` button in each
   row that opens the run's execution page.
5. **No decorative hero:** keep the page focused on status, actions, and run
   data. Chart panels are reserved for future real data and remain blank now.

At narrower widths, keep the same information order: heading,
reserved chart panels, active runs. The header may become a compact menu,
and the table may become stacked rectangular rows with the same labels and
explicit `OPEN RUN` action; do not remove key fields or rely on color alone.

### Dashboard/chart area

The initial dashboard area reserves geometric space for future charts. It
does not yet display run counts, execution outcomes, project summaries, or
other computed values. Aggregation endpoints and authoritative metric
definitions do not exist yet; blank space is intentional and should remain
visually structured rather than being filled with guessed counts or
decorative charts.

The backend permits closing a run with unfinished executions and does not
define a universal completion signal. Therefore, do not present a percentage
completion, pass rate, or “tests remaining” metric as authoritative until the
product defines what counts as complete and the API supports it. A later
execution-start count may be shown only with an explicit label such as
`STARTED EXECUTIONS`, not as test completion.

### Active-runs table

Default the list to runs that have started and are not closed. Each row
should show:

- Run name.
- Project.
- State, using explicit text such as `IN PROGRESS`.
- Start time, formatted consistently.
- An explicit `OPEN` action.

Sort by most recently started first. Pagination and a `VIEW ALL` route that
includes ready-to-start and recently closed runs can be added later; do not
mix closed runs into the active list.

The existing run query is project-scoped and paginated. The frontend requests
the first bounded page using an empty filter object (`[{}]`), then displays
runs with `started_at` set and `done_at` unset. The backend independently
limits results to projects where the authenticated caller has
`TEST_EXECUTION_READ_SCOPED`; clients must not send a self-selected project
list as a substitute for this check. Respect the query's pagination limit and
do not issue unbounded requests. Runs beyond the loaded page may not appear
until API-backed pagination is added to the table. The displayed count is
labelled `LOADED PAGE` and is not a global count.

Each active row includes an `OPEN RUN` button that navigates to that row's
`/runs/:runId` execution page.

### Empty and error states

- No accessible projects: explain that project membership is needed and
  provide the relevant next step if one exists.
- No runs: explain how to create a run and show the create action when
  permitted.
- No active runs: say so plainly and provide an explicit `VIEW ALL RUNS`
  action.
- API/network error: show a retry action and preserve the distinction from
  an empty result.

## Create-run flow

The project runs page's `+ CREATE` action opens
`/projects/:projectId/runs/new`. The wizard uses the project from the route and
requires a run name. It queries visible suites through
`POST /test-suites/query`; suite responses include categories, cases, tip
versions, version histories, and each version's environment-shape contract.
Only suites owned by this project or shared suites are shown.

The global checkbox selects or clears all cases across all suites. Suite and
category checkboxes select or clear all descendant cases; partial selections
show the native mixed state at each parent. Individual case checkboxes remain
independent. Separate Excel-style multi-select filters provide a searchable
list for suites, categories, and cases without changing selections. Category
and test-case filters match names across all suites/categories; the option
labels do not include their parent suite or category.
Expanded cases show version radio options, defaulting to each case's tip. The
second step groups selected versions by environment-shape ID and presents a
shape-specific table with one editable row per environment snapshot. Add rows
to create more matching environments; integer fields have editable number
inputs with increment/decrement controls, constrained by any minimum and
maximum declared in the shape. Pasting
tab-separated spreadsheet cells into the table fills from the active cell and
automatically appends rows as needed. Each row has an `X` action to remove it;
every shape group must retain at least one environment before submission.
Versions without a shape use a `null` environment.

The frontend submits `{run, environments, groups}` through `POST /runs`.
Each group contains its environment indices and exact selected version IDs;
the backend creates the run and its initial executions atomically. The
backend remains authoritative for project/catalog permissions and
environment validation. On success, return to that project's runs page.

Do not assume the frontend's shape validation replaces backend validation.
Display backend validation errors and preserve the wizard state so the user
can correct the run name, selections, or environment data.

The API accepts grouped environment indices and test-case-version IDs.
Repeated version/environment combinations represent distinct executions.
Each selected version is paired with every environment added to its shape
group, so the resulting execution count is the sum of those combinations.

## Run and execution flow

The run execution page at `/runs/:runId` loads a run summary from
`POST /runs/query`, whole-run filter options/counts from
`POST /runs/{run_id}/execution-filters/query`, and an initial target of 75
compact executions from `POST /runs/{run_id}/executions/query`. The backend
keeps environment groups whole, so one large group can exceed that target.
Subsequent and previous groups are requested with keyset cursors as the user
scrolls. New page data is appended/prepended before the user reaches the
loaded edge. Distant page rows are evicted from memory only after scrolling
well past them; a measured-height placeholder preserves their vertical space,
and approaching a placeholder streams that page back in before it enters the
viewport. This works in both scroll directions. Resizing the execution list,
including folding or unfolding an environment, rechecks the paging threshold
so more rows are fetched when the shorter list leaves the viewport near an
edge. The wizard still loads the full execution through
`POST /executions/get` when opened. Test-case names display their suite name
beside them. A filter toggle opens a pane hidden by default;
the pane overlays the page rather than resizing or shifting the content. It
contains assignee, environment, suite, and category slicers, in that order. Each has a
regular-expression search field, an all-items checkbox, and individual record
checkboxes; regex searches narrow only their option lists. Execution state is
a five-position control: done only, all (default), not done, ready for the
signed-in user, or running. Test-case name has a literal substring row filter.
Editing selections changes draft state; **Apply** sends them to the backend
from a fixed pane footer, and **Clear** applies the unfiltered query.
Slicer options come from whole-run metadata and are not dimmed based on other
draft selections. Run-wide progress counts do not depend on the loaded window.
The page has no page-wide select-all control. Each environment frame has a
checkbox to select its executions; selected IDs remain selected while that
frame's row data is held in an off-screen placeholder and are restored when
the segment is loaded again. The selected count includes unloaded selections;
**Clear selection** removes all selected IDs. CSV export uses the current
selection when non-empty and exports every accessible execution in the current
run when nothing is selected.
The run execution-read API returns the linked test-case-version content and
suite/category labels under `TEST_EXECUTION_READ` and project-scoped
execution-read permission. A separate `TEST_CATALOG_READ` grant is not
required to read content attached to an accessible execution; it remains
required to browse the wider catalog through catalog endpoints.
The run heading also has a sliding assignee-filter toggle. Its search and
selection are shared with the assignee slicer in the side pane, so either
control updates the same draft filter; pressing **Apply** commits it.
Visible rows are periodically revalidated through the targeted refresh API,
which updates changed revisions and removes executions that are no longer
visible. Hidden tabs suspend polling. Analytics breakdowns are lazy-loaded
when **Details** is opened, while the timing summary loads in the background
after the initial rows.
The run back link, run/project summary, and bulk-assignment toolbar remain in
a sticky header below the application header. The filter toggle sits on the
left edge of the right-side pane and moves with it. When the viewport is too
short for the sticky header to leave useful space for content, the header
returns to normal document flow.
The `PREFERENCES` control lets the viewer choose which environment fields are
shown, separately for each environment shape. All fields are shown by default;
hidden field names are persisted per shape in browser local storage and do not
require a backend preference API. Open filter, search, and menu dropdowns close
when the viewer clicks outside them.

Regex matching is case-insensitive. Invalid expressions are reported and
produce no matches until corrected.

Clicking a test-case name or double-clicking elsewhere on its row opens its
detail and work dialog; double-clicking a checkbox or other interactive
control does not open it. Row assignment and start actions use a fixed-width
column and equal-width buttons to keep the table aligned as execution state
changes. An already-started execution shows a plain `RUNNING` label instead of
an action button; a completed one shows `COMPLETED`. The dialog shows the
test-case version, execution metadata, attachments, and related executions.
Mutable environment fields, actual result, and status
from the version's status set can be saved through `POST /executions/update`.
Immutable environment fields remain visible but disabled. The API validates
the status set and environment mutability/schema. An unstarted execution can
be assigned to the viewer from its row, or selected executions can be assigned
in bulk using the same `POST /executions/assign` contract, which always takes
an `execution_ids` list (including a one-item list). The assignment API checks
that every selected execution is accessible, valid, incomplete, not running,
and in an open run; started executions must also be in a started run. The
assignee must belong to every selected run's project. Assignment is available
before start and while paused, but locked while running. Paused executions can
be reassigned in the detail dialog, by the row-level `REASSIGN TO ME` action,
or in bulk. An unassigned paused execution must be assigned before it can
resume, and only the current assignee can resume it. See the
[execution assignee handoff refactor](../refactor_execution_assignee_handoff.md)
for the rationale and implementation record.
The run and execution-read responses carry the test suite name directly from
the case-to-category-to-suite relationship, so the suite remains available
even when the version details are not visible to the caller.

An execution assigned to the viewer has a start action. Starting it opens the
execution wizard immediately. The backend requires the run to be open and
started, the execution to be valid, and the caller to be its current assignee.
Starting does not assign an unassigned execution; use the separate assignment
action first. These rules are enforced by the service, not just by disabled
frontend controls. Invalidated executions remain read-only.

### Lifecycle-driven controls

- A created run can be started by a user with setup permission.
- An open run can be populated with additional executions.
- An execution can be assigned before it starts or while paused, but not while
  running; an assignee must belong to the run's project.
- Starting an execution requires it to already be assigned to the caller.
- Resuming a paused execution requires it to be assigned to the caller.
- A run must be started before an execution can be started.
- A started, valid execution in an open run can be updated or have an
  attachment uploaded.
- A started, valid execution in an open run can be explicitly completed.
  Completion is terminal and blocks later assignment, start, update,
  invalidation, and attachment upload. Show completed state separately from
  run closure.
- A started, valid execution in an open run can be invalidated; this creates
  a replacement. Explain that the prior execution becomes read-only.
- Closing a run prevents further population and execution work. The backend
  allows closure with unfinished executions, so show a confirmation warning
  if incomplete work is present; do not claim the backend prevents it.

The UI should hide or disable controls where permission information is
available, but it must also handle `401`, `403`, and lifecycle validation
errors from the API because permissions and state may change after rendering.

### Execution work

The execution page should show the test-case version and its possible
statuses, plus the execution's environment snapshot, actual result,
assignment, attachments, and relationships. Status choices must come from
the embedded list returned for that version rather than from hard-coded
frontend values. Statuses show their configured background and detail colors
(text and border); missing colors use white and black defaults. Status-set
creation provides color swatches in an 8-by-8 hue/brightness palette and a
custom color wheel.

Environment updates should expose only mutable fields. Immutable fields can
be displayed read-only. Save only intentional changes; explicit null can
clear nullable result/status fields, while omitted values remain unchanged.

Attachment selection is queued in the execution dialog and uploaded only when
the viewer saves execution work. Upload each selected file separately through
`POST /executions/{execution_id}/attachments` as multipart form data; retain
files that fail to upload so the viewer can retry. Show uploaded attachment
names from the metadata query and provide download links through the attachment
download endpoint. Attachments are append-only in the current MVP; there is
no detach or delete action.
After a successful save, show a green confirmation bar directly below the
execution dialog header for 10 seconds.
The execution dialog footer stays compact with icon buttons while the viewer
is away from the bottom of its scrollable content. As the viewer approaches
the bottom, it gradually expands to full-height buttons with labels; at the
bottom it displays the full `SAVE EXECUTION`, `COMPLETE`, `HISTORY`, and
`CLOSE` actions that apply to the current execution state.

The run heading shows completed executions over total executions. This
completion count is independent of whether the run itself is open or closed.
The execution dialog's completion action is available only for a valid,
started execution in an open, started run. It calls
`POST /executions/{execution_id}/complete`; after success, hide editing and
attachment controls.

The `HISTORY` action calls `POST /executions/history/query` and displays the
chronological full-state revisions, actor, time, action, environment, result,
status, and completion state. Each revision includes the attachment IDs and
metadata present at that point, derived by the backend from the attachment
timeline. The frontend does not calculate historical attachment membership or
reconstruct revisions from mutable current state.

The execution-page preferences menu uses a gear button. Its first option,
`ADD TEST CASES`, opens the existing two-step run wizard for the current run.
The wizard selects visible versions and creates environment rows grouped by
shape, then submits them through `POST /runs/populate`. Population adds new
executions to the open run (including runs that have started), uses the
environment/version cross-product, and is rejected for closed runs. The
project run table provides the same editor action for every open run.

## Test catalog

The `TEST CATALOG` navigation item opens `/test-catalog`. Query suites through
the paginated `POST /test-suites/query` endpoint with an empty filter object;
continue requesting pages until the endpoint returns fewer than the page
limit. The backend remains responsible for suite and test-case visibility.
Show each suite's name and category/case counts. The `+ CREATE TEST SUITE`
action opens a short form; saving the name immediately creates an empty suite
through `POST /test-suites`. Project ownership is optional. After creation,
navigate directly to `/test-catalog/suites/:suiteId`; selecting an existing
suite opens that same workspace. The workspace must query the suite through
the authorized, visibility-filtered API even when reached by a direct URL.
An unavailable suite is not rendered from route state or cached data.
The backend trims suite names and rejects empty or whitespace-only names,
independently of frontend validation.

The suite workspace has one spreadsheet-style table with columns for name,
category, description, steps, expected result, status set, and environment
shape. Existing cases use their latest version (`tip_version`) and appear as
muted, read-only rows by default. Empty categories remain represented in the
table during normal browsing, but are temporarily hidden while draft rows are
active so they do not break up case entry. If draft rows contain category
names not in the suite, a count button opens a review dialog prefilled with
those unique names and listing existing categories. Confirming creates all
approved categories through one list-based `POST /categories` request. The
`CATEGORIES` action opens the same
dialog with a blank row for intentional category management. Backend
validation and uniqueness remain authoritative.

`ADD TEST CASES` appends an editable draft row. Pasting a TSV range into a
draft cell fills the corresponding cells and creates additional draft rows as
needed. Category, status set, and environment shape values resolve to records
already returned by the backend; invalid or missing values remain in the
draft table with inline errors and are not submitted. Status sets and shapes
can be created from the workspace using their existing focused resource
dialogs, then reloaded into the corresponding selectors. The detailed
structured-steps editor opens in a focused dialog from the row, while keeping
the user in the suite workspace.
The structured editor supports ordered steps and up to three indentation
levels; nested levels can use letter or bullet markers. It serializes the
steps as indented plain text in the existing case/version fields. `SAVE
STEPS` applies the editor changes to the draft or edit form; `CANCEL` and the
close button discard only the current step-editor changes.

Valid case rows are sent to the existing `POST /test-cases` endpoint as
non-empty lists of `TestCaseCreateRequest` objects, sequentially in batches
of at most 25. The backend accepts larger lists and imposes no list-size cap.
Each request is processed in one transaction and returns created rows in
request order. Successfully created batches are removed from the drafts. If a
batch fails, that batch and later unsent rows remain editable; earlier
successful batches remain saved. The workspace reports batch progress and
errors. While draft rows exist, a floating save/discard bar stays fixed near
the lower edge of the viewport, and the workspace warns before leaving with
unsaved drafts.

An explicit row action opens ordinary in-place case editing. Saving calls
`POST /test-cases/{test_case_id}/versions` with the current `parent_version_id`
and the edited fields. The backend alone decides whether the current version
can be edited in place or a child version must be created. The frontend does
not call a test-case update endpoint, make that lifecycle decision, or expose
version mechanics to the user. Backend write authorization and validation
remain authoritative.

Status sets are global reusable records, but each status belongs to exactly
one set. The same status name may exist in different sets; status records
cannot be relinked or unlinked. The API supports status-set creation and
population, but has no relink/unlink routes. Status sets are created
atomically with their statuses through `POST /status-sets`. Environment
shapes are JSON Schema object contracts edited through typed field controls
(string, number, integer, or boolean; required and nullable flags; optional
enum values; and mutability), then created through `POST /environment-shapes`.

Status sets are global reusable records, but each status belongs to exactly
one set. The same status name may exist in different sets; status records
cannot be relinked or unlinked. The API supports status-set creation and
population, but has no relink/unlink routes.

For consecutive cases in the same category, `CREATE & ADD ANOTHER` saves the
current case without closing the wizard or returning to category selection.
It clears the case-specific text and steps, keeps the selected category,
status set, and environment shape, and focuses the next case name. `CREATE
TEST CASE` saves and closes the wizard as before.

Description and expected result accept Markdown-compatible source text.
Steps use one textbox per item with a separate fixed-width marker label.
Enter or the check button adds the next textbox; indent controls support up
to three levels. Level one is numbered, while levels two and three can use
letter or bullet markers. The list is serialized to indented plain text,
preserving numbering and nesting. The final request creates the case and its
initial version through `POST /test-cases`, sending a one-item list of
`TestCaseCreateRequest` data referencing the selected category, status-set,
and optional shape IDs.

## Navigation and visual language

The following are design targets, not a claim that every visual detail has
been verified in the current UI. Treat the current frontend implementation as
authoritative for shipped presentation.

The overall visual direction is **raw, technical, geometric, and highly
legible**. “Beautiful” should come from alignment, proportion, typography,
contrast, and deliberate spacing—not ornamental components or soft,
rounded styling.

- Keep the left navigation pane open initially and expose it with the
  header's sidebar toggle icon. Use a short slide-in animation; respect
  `prefers-reduced-motion`.
- Organize navigation with home, expandable projects grouped by client, and
  test catalog. Project rows do not expand into runs; the project options menu
  contains `VIEW CLIENTS`, linking to `/projects/clients`.
- Anchor the account control at the bottom of the pane. Use an inset,
  low-contrast divider, a circular initials placeholder, user label, and
  caret. Open the account options upward; separate `LOG OUT` from placeholder
  account actions with a divider.
- Use square corners throughout: no rounded cards, pills, or buttons.
- Build the layout from clear rectangular regions, strong alignment, and
  consistent grid spacing.
- Use a shared visual system across routes: the same neutral canvas and ink
  colors, border weights, compact uppercase section labels, consistent page
  title hierarchy, and rectangular controls. Route-specific layouts may differ
  when their tasks differ, but should not introduce a separate visual language.
- Use a light neutral canvas (`#f5f6f7`), white content surfaces, dark ink
  (`#20262c`), muted gray borders, and restrained blue accents. Reserve red
  for errors and warnings; keep focus indicators clearly visible.
- Keep dense operational data in readable tables with aligned headers,
  restrained row treatments, and responsive horizontal scrolling where needed.
  Use the same border, surface, and text colors for equivalent table states.
- Use consistent form labels, field heights, spacing, validation placement,
  and button hierarchy. Primary actions use the dark solid treatment;
  secondary actions remain outlined or neutral. Disabled, error, and focus
  states must remain explicit and legible.
- Prefer thin rules, borders, and solid surfaces over shadows, gradients,
  glass effects, or decorative illustrations.
- Use a restrained neutral palette. Reserve high-saturation colors for
  meaningful states and warnings; pair each state color with explicit text
  or an icon so status is never conveyed by color alone.
- Use typography with a clear hierarchy: compact technical labels, readable
  body text, and strong page/section headings. Keep labels literal and
  specific.
- Make navigation and actions unambiguous. Use labelled controls such as
  `CREATE RUN`, `OPEN`, `VIEW ALL`, and `LOG OUT`; do not rely on unlabeled
  icons for primary actions.
- Make interactive regions visibly interactive with clear focus, hover, and
  disabled states. Maintain keyboard operation and adequate contrast.
- Use React Icons from the `react-icons/vsc` (VS Code) family for interface
  icons. Keep icon sizing and placement consistent with their controls, mark
  decorative icons as hidden from assistive technology, and give icon-only
  actions an accessible name. Do not draw inline SVG icons or use text glyphs
  as substitutes for interface icons. Icons may reinforce a labelled action
  but must not be the only indication of a primary action.
- Avoid decorative dashboard widgets, excess whitespace, rounded “modern
  SaaS” cards, and charts without a defined operational purpose.

The original first-milestone guidance prioritized reliable auth, a
dashboard-plus-active-runs home page, and a direct create/resume path. The
current frontend now also includes platform administration and standalone
catalog management; the dashboard chart panels remain placeholders.

## API and implementation principles

- Keep the API base URL configurable through `REACT_APP_API_BASE_URL`; use
  the development default only for local development.
- Send cookies with API requests and rely on backend CORS configuration for
  credentialed cross-origin requests.
- Use the backend's actual route paths and Pydantic response shapes. Query
  operations commonly return lists, including single-item operations.
- Keep authorization and visibility decisions on the backend. Do not infer
  access from a project ID supplied by the browser.
- Distinguish loading, empty, validation, authorization, server, and network
  states in the UI.
- Avoid logging passwords, session data, or sensitive test evidence.

## Original delivery order

The following sequence is retained as planning history; its major areas are
implemented in the current frontend:

1. Reliable session initialization, login, registration, logout, and route
   redirects.
2. Authenticated application shell and home page with accessible run lists.
3. Run detail with lifecycle actions and execution navigation.
4. Create-run wizard using visible catalog versions and environment shapes.
5. Execution work form, attachment upload/download, and invalidation
   replacement flow.

## Remaining product decisions

- What recent period should define `RECENTLY CLOSED` (for example, the last
  seven days).
- Whether dashboard metrics should remain explicitly page-scoped until the
  backend provides aggregate queries, or whether those aggregate queries
  should be added before displaying dashboard metrics.
- Whether execution progress should also be surfaced on the home/dashboard;
  the run page already shows completed executions over the run total.
- Whether an assignee-specific work list is important enough to add a
  server-side query.
