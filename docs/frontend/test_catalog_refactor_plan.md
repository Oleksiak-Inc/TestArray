# Test Catalog Frontend Refactor Plan

## Status and intent

**Status:** Implemented in the frontend and backend; validate in the
application environment before release.

This document records the design requirements, backend contract, implementation
boundaries, and completion criteria for the test-catalog redesign. The
"Current implementation and pain points" section is a description of the
pre-refactor baseline. The implementation snapshot below records the current
result; source code and backend schemas remain authoritative if they differ.

## Implementation snapshot

- `/test-catalog` lists suites returned by the visibility-filtered query.
- `/test-catalog/create` creates an empty suite and navigates directly to
  `/test-catalog/suites/:suiteId`.
- The workspace resolves the suite again through the authorized query and
  keeps existing cases read-only by default.
- Draft rows support spreadsheet paste, inline validation, a structured steps
  editor, and sequential list submissions of at most 25 cases per request.
- Missing category names are deduplicated and can be reviewed and approved
  together in the existing category dialog, which also lists categories
  already in the suite.
- Empty-category rows remain visible during browsing but are hidden while
  case drafts are active. A floating save/discard bar stays near the lower
  viewport edge while drafts exist.
- Status-set and environment-shape creation remain available from the
  workspace through the existing focused resource dialogs.
- The structured steps editor opens in a focused dialog. Saving applies its
  content to the row; Cancel or close discards only the editor's pending
  changes.
- Existing-case edits call the current version endpoint. The backend decides
  whether the current version is edited in place or a child version is
  appended; the frontend does not choose or disclose that behavior.
- The existing `POST /test-cases` accepts a non-empty list of existing
  Pydantic create-request objects. The backend processes one submitted list
  transactionally, has no list-size cap, and returns created rows in request
  order.
- Validation completed so far: changed backend modules pass Python
  compilation and `git diff --check` passes. Automated tests were not run.
  A frontend production build could not be run because frontend dependencies
  are not installed in the workspace.

When implementing this plan:

1. Re-read the current source files and API schemas listed below; source code
   and schemas take precedence over this plan if they have changed.
2. Treat backend authorization and visibility as authoritative. A suite or
   case omitted by a visibility-filtered query must remain unavailable in the
   UI; never infer access from a route ID, project list, cached object, or
   prior query result.
3. Keep the suite list, suite creation, existing cases, case entry, and case
   editing in one coherent navigation flow. Do not reintroduce nested modal
   stacks or duplicate actions.
4. Prefer reusing the existing case editor, searchable controls, validation,
   and clipboard parser over replacing them with parallel implementations.
5. Existing-case editing must use the backend's existing version-edit API and
   service. The backend decides whether the current version is edited in
   place or a child version is appended; the frontend must not duplicate or
   expose that decision.
6. New cases must use the existing `POST /test-cases` API with a list request
   body. The backend accepts the list without a size cap; the frontend sends
   polite batches of at most 25 cases.

## Executive recommendation

Replace the suite-detail modal and its nested dialogs with a routed **suite
workspace page**. Keep `/test-catalog` as the suite index. Creating a suite
should flow directly into its new workspace and stay there; opening an
existing suite should use that same workspace.

The workspace should have one spreadsheet-like case table:

- Existing test cases are displayed as muted, read-only rows by default.
- An explicit row action lets a user edit an existing case's current version.
- A single **Add test cases** action at the end of the table reveals editable
  draft row(s).
- Pasting a spreadsheet range into a draft row expands the draft table as
  needed.
- A single, clearly located save area submits pending work and reports errors
  at the affected row(s).
- The structured step editor opens as a focused dialog from a row, not as a
  separate destination or a nested modal stack.

This design separates the catalog index from the work of maintaining one
suite, provides enough space for spreadsheet columns, and removes the current
back-to-index-to-modal transition.

## Current implementation and pain points

The current frontend is split across:

- [TestCatalogPage.js](../../frontend/src/TestCatalogPage.js): paginated suite
  loading, the suite list, a suite-detail modal, and nested modal state.
- [CreateTestSuitePage.js](../../frontend/src/CreateTestSuitePage.js): a
  separate create form that creates an empty suite and navigates back to the
  catalog with a selected-suite location state.
- [SuiteBulkEditor.js](../../frontend/src/SuiteBulkEditor.js): bulk category
  entry and spreadsheet-style test-case entry in a separate dialog.
- [TestCaseCreationDialog.js](../../frontend/src/TestCaseCreationDialog.js):
  the detailed single-case wizard, category creation, status-set and
  environment-shape creation.
- [App.js](../../frontend/src/App.js): route declarations for the catalog and
  suite creation.
- [App.css](../../frontend/src/App.css): catalog, modal, bulk table, and
  wizard styling.

The suite modal currently offers category creation, bulk case creation, and
an ellipsis menu. The case list has a separate details control; the bulk
editor is another dialog; the detailed wizard is a third route into case
creation. Resource creation can introduce further dialogs. The result is
multiple overlapping ways to perform related work.

There is already useful behavior to preserve:

- `parseClipboardTable` parses tab-separated clipboard data, including quoted
  cells and quoted newlines.
- Pasted ranges can populate multiple editable rows.
- Bulk validation identifies missing or invalid category, status-set, and
  shape selections.
- Valid rows can succeed while invalid or failed rows remain available for
  correction.
- The detailed wizard supports ordered, nested steps and keeps shared
  selections for consecutive case creation.
- Suite queries return cases, tip versions, and complete ordered version
  histories.

The refactor should consolidate and reuse these behaviors rather than discard
them.

## Goals

1. Keep suite creation and suite maintenance in a continuous flow.
2. Present existing and pending test cases in one consistent table.
3. Make spreadsheet paste the fastest path for adding multiple cases.
4. Keep detailed test-case authoring available without a second modal flow.
5. Make editing an existing case explicit and safe under the version
   lifecycle.
6. Eliminate duplicate entry points for the same action.
7. Preserve category, status-set, shape, validation, and authorization
   semantics already enforced by the API, including visibility-filtered
   suite and case reads.
8. Provide clear loading, saving, partial-success, and error states.
9. Keep the workspace usable on narrow screens and with keyboard/screen-reader
   navigation.
10. Submit new case rows through the existing list-based `POST /test-cases`
    request, with frontend batches of at most 25 rows.
11. Make existing-case editing a guided, ordinary edit/save interaction.
    Delegate version lifecycle and persistence to the backend service.

## Non-goals for the initial frontend refactor

- Do not change the test execution workflow or the version selected by a run.
- Do not change the backend's existing version lifecycle as part of the
  frontend redesign. The existing `POST /test-cases` API and service must be
  extended from one create request to a list of Pydantic case-create requests.
  Keep the existing route and response model; do not introduce a parallel
  bulk endpoint.
- Do not add suite rename/ownership editing unless a separate backend API is
  designed and implemented.
- Do not add case deletion, rollback, version deletion, or category movement
  to the primary table workflow. Those lifecycle actions have separate
  restrictions and should be scoped independently if needed.
- Do not make test cases shareable between suites. A case belongs to one
  category and therefore one suite.
- Do not create cases by issuing one API request per row from the spreadsheet
  flow. Use the existing list-based API, sending batches of at most 25 from
  the frontend. The backend must not impose a maximum list size. A multi-batch
  import can still partially complete across requests; report outcomes
  according to the API's actual transaction semantics.
- Do not replace the searchable resource selectors or structured step editor
  with raw database IDs or raw JSON.

## Proposed navigation and page lifecycle

### Routes

Keep `/test-catalog` as the suite index. Keep `/test-catalog/create` as the
entry route for suite creation so existing navigation remains recognizable.
Add a suite workspace route, proposed as:

```text
/test-catalog/suites/:suiteId
```

The exact path can follow existing routing conventions, but it must identify
the suite in the URL so refresh, browser Back, and direct links work.

### Create flow

1. The user chooses **Create test suite** from the index.
2. The create view asks for:
   - Suite name.
   - Ownership: Shared, or a project selected from visible projects.
3. Validate a non-blank suite name in the UI and continue to rely on backend
   validation as authoritative.
4. Submit `POST /test-suites`.
5. On success, navigate directly to the new suite workspace. Do not navigate
   to `/test-catalog` in between.
6. In the workspace, show the saved suite name and ownership at the top. A
   short transition may collapse the create panel into this header, but the
   animation must not delay interaction, hide errors, or be required to
   understand the page.
7. The user adds categories and cases without leaving the workspace.

The backend creates the suite immediately and permits an empty suite. If the
user leaves before adding cases, the empty suite remains. Make this lifecycle
clear in the UI; do not imply that the suite is only persisted by the later
case-table save.

Project options are loaded from the project query API. If project loading
fails, show the error and allow an explicitly selected Shared suite only if
that is safe in the current UI. Do not silently convert a project-owned suite
request into a shared suite. While project options are loading, prevent
selection of a project that has not been loaded.

### Existing suite flow

Selecting a suite from the index navigates to the same workspace route used
after creation. The route loads or resolves the visible suite through the
existing paginated suite-query contract. Handle an inaccessible or missing
suite as an explicit unavailable state rather than rendering a success-shaped
empty workspace. Use wording that does not confirm whether a non-visible suite
exists.

The backend's visibility-filtered result is the source of truth:

- The suite index must contain only suites returned by the authorized suite
  query. Do not fill it from a project list or a client-side cache.
- A direct workspace URL must still resolve through the authorized query. A
  suite ID in the path is an identifier, not authorization.
- Do not render a suite from `location.state`, browser storage, or stale
  in-memory data if the current query does not return it.
- If the query omits a suite or the backend denies access, do not issue
  follow-up category, case, or version queries that attempt to reveal its
  contents. Show a generic “Suite unavailable” state and a route back to the
  catalog.
- Within a suite the user is authorized to see, render the suite response as
  returned. Do not locally hide individual cases to simulate authorization.
- Mutations must still be sent to the backend and their authorization errors
  surfaced; visibility observed during a prior read is not a write grant.

The index continues to show suite name and category/case counts. It remains a
place to choose a suite, not a second place to edit suite contents.

### Suite metadata

The current documented API creates and queries suites, but does not expose a
suite update endpoint. Consequently, the workspace header should present the
created name and ownership as read-only metadata. Do not render editable
metadata controls that cannot be persisted. If suite editing is later
required, treat that as a backend/API dependency with its own authorization
and validation design.

## Proposed workspace layout

```text
← Test Catalog

TEST SUITE
Suite name                         Shared | Project name
N categories · M test cases        [suite-level secondary actions, if needed]

Category | Name | Description | Steps | Expected result | Status set | Shape
----------------------------------------------------------------------------
Existing case rows (read-only, muted)
Existing case rows (read-only, muted)
...case-details disclosure where requested...

                         [ + Add test cases ]

Editable draft row(s), only after the user asks to add or edit
----------------------------------------------------------------------------
Sticky or clearly visible save area: pending count | Cancel drafts | Save
```

The exact visual treatment should follow the existing technical, high-contrast
style. Use alignment and typography rather than decorative chrome. The design
must preserve visible focus, readable disabled/read-only states, and clear
error contrast.

### Table columns and data

The new-case spreadsheet columns, in the stable paste order, should be:

1. Name
2. Category
3. Description
4. Steps
5. Expected result
6. Status set
7. Environment shape

This preserves the current bulk-entry order documented in
[frontend_flow.md](./frontend_flow.md). Keep that order stable so users can
paste existing spreadsheets predictably.

Field requirements:

- **Name:** required; trim before submission; reject whitespace-only values.
- **Category:** required; must resolve to a category belonging to this suite.
- **Description:** optional; preserve supported Markdown-compatible source.
- **Steps:** optional; store the existing serialized step text format.
- **Expected result:** optional; preserve supported Markdown-compatible
  source.
- **Status set:** required; resolve to an existing status-set ID.
- **Environment shape:** optional; resolve to an existing shape ID.

Use readable labels in controls. Never ask a user to enter numeric IDs.
Existing shapes can continue to use an understandable label such as the
existing `Shape #<id>` label until the product defines user-facing shape
names.

The current table is wide. On desktop, allow horizontal scrolling within the
table region, keep the column header visible while scrolling, and consider
sticky Category and Name columns if they remain usable at the actual target
width. Do not shrink text fields until their contents are unusable. On narrow
screens, retain a deliberate horizontal table scroll or provide a compact
row-detail presentation; do not allow the entire page to overflow
horizontally.

## Spreadsheet entry behavior

### Adding draft rows

- Show one **Add test cases** action at the end of the existing case list. Do
  not also show a duplicate toolbar button.
- Activating it reveals an editable row and focuses its Name field.
- Additional empty rows may be created by pasting a multi-row TSV range or by
  an explicit add-row action available within the draft area.
- Pasting a TSV range into any draft cell should fill from that row and
  column, creating draft rows when the paste extends past the current end.
- A paste that contains only a single ordinary value should follow normal
  browser paste behavior for that cell; intercept only tabular clipboard
  content.
- Preserve quoted-cell and newline behavior of `parseClipboardTable`.
- If pasted columns extend beyond the known columns, ignore the extra cells
  rather than inventing fields.
- Clear or recompute validation errors for cells changed by paste.
- Do not let a paste mutate the read-only existing rows.

### Resolving pasted values

For category, status set, and shape cells, resolve text case-insensitively
against the loaded option labels, following the current bulk editor's
behavior. Keep unresolved text visible and attach an inline error to the
affected cell. Do not silently choose the first option or discard a pasted
value.

If a pasted category does not exist in this suite, offer a contextual
**Create missing category** action. It should open an inline category editor
or panel, preserve all case drafts, and provide a clear way to return. Do not
open a separate category modal on top of a case modal.

Category names are unique within a suite. Keep the frontend duplicate
feedback, including duplicate names within the current draft batch, while
letting the API enforce the final rule. Category creation can use the existing
list-based `POST /categories` endpoint; the endpoint is atomic for its
submitted category list, so report its failure without claiming that some
categories were created.

### Detailed authoring

Keep the current structured step editor, including ordered/nested step
markers, and open it in a focused modal from a draft or edit row. The user
must be able to save step changes back to the row or cancel/close the editor
without applying them. Do not introduce a separate destination or a stack of
blocking dialogs.

Spreadsheet text in the Steps column is plain serialized step content. The
detailed editor must load and save that same representation using the
existing serialization rules. Switching between spreadsheet and detailed
editing must not silently erase content or reset marker/indent structure.

### Saving new cases

- Provide one primary save action for pending rows. It should be clearly
  separate from category/resource creation.
- Validate all draft rows in the frontend and show cell-level errors. Do not
  include invalid rows in a submitted batch; keep them visible and editable.
- Submit each frontend batch as a JSON list to the existing `POST /test-cases`
  route. Each list item uses the existing case-create shape: `category_id`,
  `status_set_id`, and `initial_version` fields, including optional
  `environment_shape_id`.
- Any retained one-case authoring caller sends a one-item list to the same
  API. The suite workspace does not expose a separate single-case wizard, and
  the spreadsheet flow must not issue one request per row.
- Split valid draft rows into frontend batches of at most 25. Submit batches
  sequentially by default to limit backend load. The backend accepts lists
  larger than 25 from other callers; the 25-row limit belongs only to the
  frontend workflow.
- The backend validates and processes the complete submitted list in one
  service operation and one database transaction. A request either creates
  all its cases and initial versions, or creates none. There is no backend
  maximum list size.
- The API returns the created cases as a list in the same order as the
  submitted list. The frontend uses this ordering to map returned cases to
  draft rows.
- If a batch fails, keep all rows from that batch and all not-yet-submitted
  rows available for correction. Do not resend already successful batches.
- Show an overall summary that distinguishes successful batches, a failed
  batch, and unsent cases. Never report “all saved” if any case remains
  unsaved.
- Disable duplicate submission while a batch is in progress. Do not discard
  user-entered drafts on a network or server error.
- A sequence of 25-row requests is not atomic as a whole. Earlier batches
  remain committed if a later request fails. Reconcile with the backend
  before retrying when a network error leaves the outcome of a batch unknown.
- Handle ambiguous network outcomes safely. If a batch's commit status is
  unknown, reconcile with the backend before retrying; never blindly retry
  and risk duplicates.
- After successful changes, update the displayed suite data or re-query the
  focused suite. Prefer re-querying when needed to obtain authoritative
  category, tip, and history data rather than constructing incomplete
  response objects in the browser.

## Existing-case rows, detail, and editing

### Read-only default

Existing cases should be visually quieter than pending drafts and should not
look like active input fields. Their cells must not be editable merely by
clicking them. Keep category and current tip values visible so users can scan
the suite.

Provide a clear per-row **Edit** action. Do not make a details icon, a
double-click, or a hidden gesture the only way to edit.

### Details

Expand a row inline to show useful case content. Use `tip_version` as the
current case data. The backend may return complete version histories as part
of the suite response, but version IDs, parent relationships, and the
mechanism used to save an edit are backend details, not part of this
redesign's user-facing workflow. Do not add a version-history editor or make
the user choose which version to update.

### Edit interaction

Activating **Edit** opens a guided editor prefilled from the case's current
`tip_version`. The user edits the case fields and chooses **Save** or
**Cancel**; they do not choose a version or need to understand version
history. Keep the edit form in the workspace table and open the detailed
steps editor in a focused dialog. Canceling that dialog discards only pending
step-editor changes; it does not cancel the whole case edit.

The editable fields are those accepted by the existing version-edit API:

- Name
- Description
- Steps
- Expected result
- Status set
- Environment shape

Keep category read-only in this edit flow. Category changes are a separate
backend operation with separate lifecycle and permission rules; do not
silently add category movement to case editing.

Offer explicit **Save changes** and **Cancel** actions. Cancel restores the
read-only view without changing server data. While saving, prevent duplicate
submissions and preserve the user's edits if the request fails.

Submit through the existing version-edit API:

```text
POST /test-cases/{test_case_id}/versions
```

Submit the current `parent_version_id` required by the API, along with the
changed fields. The UI must use the backend's current-tip and authorization
checks; it must not write case/version records directly or route edits
through unrelated create, fork, category, rollback, or delete operations.

The backend service is the source of truth for persistence. In the current
implementation, it edits the current version in place while the case is
unused, and appends a child version once any version in the case history has
an execution. Keep that behavior unless the backend itself is deliberately
changed. The frontend must not determine execution use, select an alternate
API based on guessed state, or promise a specific persistence outcome.

From the user's perspective, Save updates the case. Do not show a “create
version” workflow, version IDs, parent IDs, or a message explaining whether
the backend edited in place or appended a version. Show ordinary success or
validation/conflict feedback.

The endpoint returns a version response, not the complete suite/case
response. After success, refresh the active suite or update the displayed
case from authoritative response data without exposing the internal version
mechanism. If the backend rejects a stale tip, retain the user's changes,
refresh the case, and guide the user through reviewing and saving again; do
not automatically retry against a different tip.

## Categories, status sets, and environment shapes

### Categories

Categories belong to one suite and can exist without cases. Create them from
the category selector's contextual action or the suite workspace's category
section. Do not retain both a category toolbar action and another equivalent
entry point.

When case-entry validation finds missing categories, show a focused action
that creates them while preserving all pending rows. Do not require the user
to close the case editor, visit another screen, and re-enter spreadsheet data.

### Status sets

Status sets are global reusable records and are required for new cases and
version edits. Offer search/select in the table or row editor. Provide a
contextual **Create status set** affordance associated with that selector.
After successful creation, make the new set available and select it for the
active row if that matches the current workflow.

Status-set creation includes its statuses and uses the existing
`POST /status-sets` contract. Do not move statuses between sets or treat
status names as globally unique.

### Environment shapes

Environment shape is optional for a new case or version. Offer a searchable
selector and a contextual **Create environment shape** affordance. Preserve
the existing typed schema editor and validation; do not expose raw JSON as
the only authoring path. After successful creation, make the shape available
and select it for the active row if appropriate.

These are distinct resource-creation operations, but they should not require
a generic ellipsis menu or a stack of nested dialogs. Prefer a single
contextual in-page panel that can host the relevant existing form and return
to the same row with its entered data intact.

## API and data contract

Use the existing APIs unless implementation uncovers a concrete contract gap:

| Operation | Current API/backend state | Frontend expectation |
|---|---|---|
| Load suites/workspace | Paginated `POST /test-suites/query` | Continue pagination as currently required; backend controls visibility. |
| Create suite | `POST /test-suites` | Create empty suite, then route directly to its workspace. |
| Create category/categories | `POST /categories` with a list | Preserve pending case data; handle the endpoint's atomic category-batch result. |
| Load categories | `POST /categories/query` or suite response | Use categories belonging to the active suite only. |
| Load status sets | `POST /status-sets/query` | Resolve displayed names to IDs; status set is required for case/version. |
| Load environment shapes | `POST /environment-shapes/query` | Resolve the existing shape label to ID; optional field. |
| Create test cases | Existing `POST /test-cases`; change request body from one `TestCaseCreateRequest` to a non-empty list of them | The frontend sends a JSON list in batches of no more than 25. The backend accepts any list size; it has no 25-item cap. |
| Query test cases | `POST /test-cases/query` | Returns tip plus ordered versions; no standalone GET is documented. |
| Edit existing case | `POST /test-cases/{id}/versions` | Include current `parent_version_id`; the existing service validates and decides how to persist the edit. The UI presents ordinary Edit/Save behavior. |

Do not add client-side authorization assumptions. Catalog read/write gates
and project-scoped permissions are enforced by the API. A project-owned
suite's write may be denied even when it was visible in a previous query;
show the API error, retain drafts, and do not present success.

### Existing `POST /test-cases`: list request and service behavior

The current endpoint accepts one `TestCaseCreateRequest` and returns a list
containing the created case. Change this existing endpoint; do not add a
second route. The request body becomes a non-empty JSON list of the existing
Pydantic request objects:

```text
POST /test-cases
Body: list[TestCaseCreateRequest]
Response: list[TestCaseQueryResponse]
```

Each list item keeps the existing shape:

```json
{
  "category_id": 8,
  "status_set_id": 3,
  "initial_version": {
    "name": "Example case",
    "description": null,
    "steps": "1. Perform the action",
    "expected_result": "The expected outcome",
    "environment_shape_id": null
  }
}
```

Implement the list body using the repository's existing Pydantic/FastAPI
patterns for list creation, such as `POST /categories` and
`CategoryService.create_many`. In particular:

- Require at least one request object, but do not set a maximum list length
  on the backend.
- Keep the same route, `TEST_CATALOG_WRITE` permission, and
  `TestCaseQueryResponse` list response model.
- Add a service-level create-many request model that holds the list of
  existing case-create request models and the authenticated `user_id`.
  Inject the actor from `permission_check`; never accept it from the request
  body.
- Add `TestCaseService.create_many` (or an equivalent service operation) and
  have the route call it. Preserve `TestCaseService.create` as a one-item
  compatibility wrapper if internal callers need it.
- Reuse the current per-case checks: category visibility, owning-suite
  write permission, status-set existence, environment-shape existence, and
  initial-version validation. Validate every item before committing.
- Create each case and its initial version through the same models and
  relationships as the current service. Commit the full submitted list in a
  single transaction; if an item fails validation or persistence, roll back
  the list rather than returning a partial success.
- Return one `TestCaseQueryResponse` per request item, in request order, with
  tip and history populated from the same query/response mapping used today.
- Do not impose the frontend's batching policy in the schema, route, or
  service. Requests larger than 25 remain valid at the backend.

The frontend is responsible for resource-friendly batching. The spreadsheet
workflow divides valid rows into groups of at most 25 and makes one request
to the existing `POST /test-cases` endpoint per group, sending a JSON list in
each request. It submits batches sequentially by default. A one-case authoring
action sends a one-item list to the same endpoint.

Each request is transactional. If a batch fails, retain all of its rows and
all later unsent rows; previously successful batches remain saved. Report
batch success/failure based on the actual API response, and reconcile with
the server before retrying when a network error leaves the result unknown.

### Response refresh and stale data

After create/edit operations, keep the workspace consistent with the server.
The suite query can return all categories, cases, tips, and histories for a
suite in one response. Re-query the active suite after a save if local
construction would omit response fields or if the mutation response is not
enough to refresh the visible case.

If the API rejects an edit because `parent_version_id` is stale:

1. Keep the user's edited values available.
2. Explain that the case changed since it was loaded.
3. Refresh current server data.
4. Let the user compare or re-apply their edits deliberately.

Do not automatically retry a stale edit against the new tip; that could
overwrite another user's work.

## Loading, validation, and error states

The workspace should distinguish:

- Initial suite loading.
- Project/resource option loading.
- Empty suite with no categories or cases.
- Suite with categories but no cases.
- Pending new rows.
- Pending edit draft.
- Save in progress.
- Partial success.
- Complete success.
- Row validation errors.
- Request/API errors.
- Permission denial.
- Stale-version conflict.
- Failed resource reload with retry.

Errors must be visible and tied to the action or row that caused them.
Preserve draft state when options fail to load or a save fails. Retry should
reload the failed resource without discarding the user's work. Avoid broad
catch-and-ignore logic and avoid success-shaped fallback data.

## Accessibility and interaction requirements

- Use semantic table markup with column headers and row associations.
- Give each input an accessible label identifying both field and row.
- Keep keyboard focus visible in read-only, draft, expanded-detail, and
  contextual-panel states.
- Ensure all actions are reachable and operable without a pointer.
- Announce save completion, partial success, and row errors through
  appropriate status/alert semantics.
- Do not rely on color alone to distinguish read-only, editable, invalid, or
  saved rows; use labels, borders, icons, and text as well.
- When opening an inline editor/panel, place focus predictably; when closing
  it, restore focus to the control that opened it.
- If any dialog remains for a truly blocking confirmation, preserve focus
  management and modal keyboard behavior. The primary authoring workflow
  should not depend on nested dialogs.
- Respect reduced-motion preferences for the create-to-workspace transition.

## Suggested implementation sequence

### Phase 1: Routing and workspace shell

- Add a routed suite workspace page or convert the existing catalog detail
  experience into one.
- Preserve `/test-catalog` as the index.
- Update suite creation so success navigates directly to the new workspace.
- Update suite selection to navigate to the workspace route.
- Load the selected suite using existing query behavior and handle not-found,
  permission, loading, and empty states.
- Display suite metadata as read-only after creation; do not imply that
  metadata can be edited.

### Phase 2: Unified case table and list-based case creation

- Move the existing case list and details into the workspace table.
- Add the new-case draft state to that same table.
- Reuse `parseClipboardTable` and current combobox/validation patterns.
- Keep existing rows read-only by default and remove duplicate add-case
  buttons.
- Change the existing `POST /test-cases` body to a non-empty list of
  `TestCaseCreateRequest` Pydantic objects. Do not add a separate route.
- Add a service-level list request model that receives the authenticated
  actor from the API, and a `TestCaseService.create_many` operation.
- Reuse the current single-case visibility, write authorization, resource
  validation, and initial-version creation rules for each item.
- Process and commit the full submitted list in one transaction, return the
  created cases in request order, and do not impose a backend list-size cap.
- Change all frontend creation callers to send a JSON list to the existing
  endpoint. In the spreadsheet workflow, chunk valid rows into sequential
  requests of no more than 25 and report progress/failures without losing
  unsaved rows.
- Keep successful batches saved and never retry them automatically.

### Phase 3: Detailed authoring, category review, and resources

- Open the current structured step editor in a focused dialog from a row.
- Provide Save, Cancel, and close actions; Cancel and close must not apply
  pending step changes.
- Support conversion between serialized Steps cell text and the structured
  editor without data loss.
- Detect unique missing category names from draft rows and offer a
  count-labeled review action.
- Prefill the existing category dialog with those names, display existing
  categories there, and create approved names in one list request.
- Add contextual category, status-set, and environment-shape creation.
- Remove the obsolete category toolbar, generic ellipsis path, and nested
  case-creation modal paths when their functionality is available in the
  workspace.

### Phase 4: Existing-case version editing

- Add explicit row Edit, Save changes, and Cancel actions.
- Submit edits with the current tip ID as `parent_version_id`.
- Use the existing version-edit API and service for existing-case content
  edits. Do not call unrelated case/category update, create, fork, rollback,
  or delete operations to implement a normal edit.
- Do not duplicate the service's execution-history check or persistence
  decision in frontend state.
- Keep category read-only in version editing.
- Refresh authoritative suite/case data after successful mutation.
- Handle stale-tip, permission, and validation errors without dropping user
  edits.
- Do not expose version IDs, version creation, or the backend's in-place vs
  append decision in the ordinary edit/save interaction.

### Phase 5: Responsive and interaction polish

- Tune wide-table layout, header/column stickiness, and narrow-screen
  behavior.
- Verify keyboard navigation, focus restoration, announcements, and reduced
  motion.
- Remove obsolete styles and state only after confirming no other route uses
  them.
- Update [frontend_flow.md](./frontend_flow.md) to describe the shipped flow
  after implementation, not before.

## Acceptance criteria

The refactor is ready for product review when all of the following hold:

### Navigation

- A user can create a suite and proceed directly to its workspace without
  returning to the catalog index.
- The workspace URL identifies the suite and survives page refresh.
- Selecting an existing suite opens the same workspace layout.
- The suite list and workspace contain only suites returned by the
  visibility-filtered backend query.
- A direct URL, cached object, or `location.state` value cannot make a
  non-visible suite appear. An inaccessible or missing suite gets a generic
  unavailable state without exposing its contents or confirming its
  existence.
- Browser Back returns to the suite index. If pending work would be
  discarded, warn the user or let them cancel navigation.

### Case table and creation

- Existing cases and new drafts appear in one consistent table.
- Existing cases are read-only by default and have a discoverable explicit
  edit action.
- There is exactly one primary **Add test cases** entry point.
- Pasting a multi-row TSV range into a draft cell creates/populates the
  required draft rows in the documented column order.
- Quoted tabs/newlines remain valid cell content according to the existing
  clipboard parser.
- Invalid resource names remain visible and receive actionable inline
  feedback.
- New case creation sends a JSON list to the existing `POST /test-cases`
  endpoint; the spreadsheet workflow does not issue one request per row.
- Each frontend spreadsheet request contains no more than 25 cases, while
  the backend accepts a list larger than 25.
- The backend validates and processes the complete request list in one
  transaction and returns created cases in request order.
- Successful batches, failed batches, and later unsent rows are
  distinguishable; failed/unsent data is not lost.
- Partial success across multiple batches is reported accurately, and
  successful batches are not automatically submitted again.

### Detailed editor and resources

- The detailed structured step editor remains available from the table
  in one focused dialog with a non-applying Cancel/close path.
- Editing steps in either representation does not silently erase content.
- Category/status-set/shape creation does not discard case drafts.
- New resources become available to the active row after successful
  creation.

### Existing-case editing

- A user can edit the current tip's version fields from the workspace.
- Category is not silently included in a version update.
- The update includes the current `parent_version_id`.
- The UI calls the existing version-edit endpoint and lets the backend
  service determine persistence behavior.
- The UI does not disclose whether the backend edited the current version or
  appended a child version.
- A successful edit refreshes the displayed case from authoritative server
  data without presenting version history as part of the ordinary workflow.
- Stale-tip, write-permission, and validation failures are visible and do not
  discard the user's edits.

### Security and data integrity

- The UI does not treat previously loaded data as proof of write permission.
- API denial does not appear as a successful save.
- The user cannot accidentally create a project-owned suite as shared due to
  a project-option loading error.
- Existing execution references and version history remain server-managed.

## Product decisions and dependencies

1. **Version behavior:** use the existing backend service and API behavior.
   The frontend does not choose, duplicate, or explain the in-place-versus-
   append decision. Do not change backend version semantics as part of this
   frontend refactor.
2. **List case creation:** required API/service change on the existing
   `POST /test-cases` route. Accept a non-empty list of the current
   `TestCaseCreateRequest` objects, process it in one service transaction,
   and return results in request order. The backend has no list-size cap;
   the refactored frontend limits each spreadsheet request to 25 cases.
3. **How dense should the table be?** The proposed default is a wide,
   horizontally scrollable spreadsheet table with all seven fields. If the
   target user prefers fewer visible columns, use a compact table with an
   inline detail editor, but preserve TSV column order and discoverability.
4. **Suite metadata editing:** No update API is currently documented. Keep
   metadata read-only after creation unless separately approved and
   implemented end-to-end.
5. **Category movement:** Keep it outside the initial version editor. If
   requested later, use the existing category endpoint and respect the
   rule that cases with executions cannot change category or suite.
6. **Version-history presentation:** Keep backend version IDs/history
   mechanics out of the ordinary user workflow. The backend may continue
   returning histories for its existing consumers; the frontend redesign
   should not turn them into a new user-facing version-management feature.

## Source-of-truth references

Re-read these files before implementing; they describe the current behavior
this proposal is designed around:

- [Test catalog frontend](../../frontend/src/TestCatalogPage.js)
- [Suite creation frontend](../../frontend/src/CreateTestSuitePage.js)
- [Bulk editor and clipboard parser](../../frontend/src/SuiteBulkEditor.js)
- [Detailed case wizard and resource creation](../../frontend/src/TestCaseCreationDialog.js)
- [Frontend routes](../../frontend/src/App.js)
- [Catalog styles](../../frontend/src/App.css)
- [Test catalog architecture and version lifecycle](../architecture_test_catalog.md)
- [Catalog frontend flow documentation](./frontend_flow.md)
- [Test-case API routes](../../app/backend/api/v1/test_catalog/test_cases.py)
- [Test-case service and version editing](../../app/backend/services/test_catalog/test_cases.py)
- [Test-case schemas](../../app/backend/schemas/test_catalog/test_cases.py)
- [Version schemas](../../app/backend/schemas/test_catalog/test_case_versions.py)
- [Suite API routes](../../app/backend/api/v1/test_catalog/test_suites.py)
- [Suite schemas](../../app/backend/schemas/test_catalog/test_suites.py)
