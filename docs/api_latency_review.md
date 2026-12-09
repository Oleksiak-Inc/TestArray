# API latency review

## Scope and interpretation

This review uses the supplied averages, maxima, and request counts, and the
current route/service implementation. These aggregates do not include query
timings, pool-wait timings, or response-size data, so the bottlenecks below are
the most likely code-path costs, not measured component-level attribution.
The request logger measures API processing through response preparation and
does not include the logger acknowledgement wait; see
[request logging design](./request_logging_design.md).

The maxima are much higher than the averages on several routes. Treat those
as occasional tail events, not evidence that every request is slow. The
observations are from page-review activity rather than representative live
traffic.
The analytics implementation was subsequently rewritten to aggregate in SQL;
the listed analytics timings are pre-change measurements and do not establish
whether that rewrite improved latency.

| Route | Avg ms (max ms; requests) | Likely largest cost in code | Improvement |
|---|---:|---|---|
| `/environment-shapes/query` | 25.54 (54.60; 22) | One paginated table query plus the shared session and permission checks. The handler itself is simple ([service](../app/backend/services/test_catalog/environment_shapes.py)). | None indicated. |
| `/status-sets/query` | 35.14 (142.20; 22) | Fetching status sets and their statuses with `selectinload` (a bounded extra query), plus permission checks ([service](../app/backend/services/test_catalog/statuses.py)). | None indicated; this avoids per-set N+1 reads. |
| `/clients/query` | 39.25 (109.31; 13) | Project-scoped visibility filtering and the client/project existence test ([service](../app/backend/services/projects/clients.py)). | None indicated at this latency. |
| `/project-memberships/query` | 40.05 (174.34; 96) | Scoped-project permission filtering followed by joins to projects, users, and roles ([service](../app/backend/services/projects/project_members.py)). | None indicated; the query is already a single joined, paginated read. |
| `/executions/assign` | 40.45 (129.68; 26) | Permission-scoped validation, row locks, current-revision reads, and revision writes ([service](../app/backend/services/test_execution/executions.py)). | None indicated; the extra work protects assignment consistency. |
| `/executions/{execution_id}/complete` | 42.20 (72.25; 11) | Locking the run and execution, reading the current revision, then writing the completion revision ([service](../app/backend/services/test_execution/executions.py)). | None indicated; do not weaken the transactional checks for this latency. |
| `/projects/query` | 46.06 (241.31; 259) | Project-scoped permission filtering and a joined client read ([service](../app/backend/services/projects/projects.py)). | None indicated; the page-review average is low despite the high request count. |
| `/test-cases` | 48.42 (170.10; 51) | Search filters can use leading-wildcard `ILIKE`; selected cases also load version history ([service](../app/backend/services/test_catalog/test_cases.py)). | No change indicated now. If larger catalogs make text searches slow, confirm with query plans before considering PostgreSQL trigram indexes. |
| `/executions/{execution_id}/start` | 53.22 (273.77; 16) | Sequential run/execution locks and current-revision lookup before appending a start revision ([service](../app/backend/services/test_execution/executions.py)). | None indicated; this is consistency-sensitive write work. |
| `/executions/update` | 57.95 (195.39; 31) | Sequential locks and reads for the current revision, test-case version, and status validation before writing the new revision ([service](../app/backend/services/test_execution/executions.py)). | None indicated at this latency. |
| `/users/me` | 75.13 (1,275.47; 110) | Session validation, user lookup, and effective-permission lookup ([route](../app/backend/api/v1/identity/user.py), [session service](../app/backend/services/security/session.py)). The large max suggests intermittent tail delay, not necessarily expensive handler logic. | Do not cache permissions based on this sample. Capture per-query and connection-pool wait timings if the spikes recur. |
| `/test-suites/query` | 82.53 (256.40; 32) | Builds a nested response by reading suites, categories, case tips, and all versions for the returned cases ([service](../app/backend/services/test_catalog/test_suites.py)). | No immediate change indicated. If large suites dominate, consider loading version history on demand rather than in every suite response. |
| `/executions/get` | 99.60 (350.24; 80) | A multi-join execution lookup with a latest-revision subquery, followed by visible-version and status reads ([service](../app/backend/services/test_execution/executions.py)). | Profile the SQL and response construction before changing it; the current average alone does not identify a specific wasteful step. |
| `/users/query` | 192.80 (1,653.48; 10) | The endpoint is a paginated OR-filtered user query; the maximum is a large outlier for this small sample ([service](../app/backend/services/identity/user.py)). | No query rewrite justified yet. Add query/pool timing if this tail latency is reproducible, then inspect the actual filter and query plan. |
| `/analytics/runs/{run_id}/categories/query` | 244.95 (657.58; 116) | SQLAlchemy Core CTE/window expressions read revision history, derive active intervals, filter completion dates, and aggregate statuses/categories in PostgreSQL ([service](../app/backend/services/test_execution/analytics.py)). | Python now assembles grouped rows into the response models. Measure query plans and database execution time on representative runs before considering a maintained aggregate/read model. |
| `/runs/query` (pre-split) | 420.73 (1,824.53; 169) | Before the API split, each paginated run expanded to all executions and nested test-case versions/statuses; execution detail was not separately paginated ([service](../app/backend/services/test_execution/runs.py)). | This measurement predates the split. `/runs/query` now returns summaries; measure it alongside `/runs/with-executions/query` to quantify the improvement. |
| `/analytics/runs/{run_id}/environments/query` | 474.70 (752.40; 26) | SQLAlchemy Core CTE/window expressions derive timing from revisions and group latest JSONB environments/statuses in PostgreSQL ([service](../app/backend/services/test_execution/analytics.py)). | Highest recorded average, but the timing sample predates the SQLAlchemy/Core and Python response-assembly refactor. Re-measure first; inspect query plans before considering indexes or a read model. |
| `/auth/login` | 559.05 (1,054.40; 15) | Password verification uses bcrypt, followed by session creation and commit ([service](../app/backend/services/identity/authentication.py), [password hasher](../app/utils/security/password.py)). Bcrypt's deliberate CPU cost is likely the main normal-path work. | No speed-up recommended without a security review of the password-hashing cost. Investigate the 14 ms minimum separately: it may represent an early rejection path rather than successful bcrypt verification. |

## Priorities

1. Measure the summary and full run-with-executions endpoints at representative
   run sizes to quantify the API split.
2. Re-measure the two run analytics paths at representative run sizes after
   the SQL aggregation rewrite; inspect query plans before changing the
   database design.
3. If the high maxima for `/users/me` and `/users/query` recur, capture SQL
   execution and connection-pool wait breakdowns before changing those
   handlers.

For the remaining routes, the supplied averages do not justify a code change.

## Run query API split

The API split is implemented. `POST /runs/query` returns summaries for project
lists and the add-to-run flow, while
`POST /runs/with-executions/query` returns latest execution state, visible
test-case version details, and statuses for the execution page.

### API contracts

- `POST /runs/with-executions/query` uses explicit `RunWithExecutions`
  request, service request, response, and service method names.
- `POST /runs/query` returns run identity,
  project, name, creation, and lifecycle fields; do not load executions,
  revisions, test-case versions, or statuses.
- Both routes share run filtering and preserve filter semantics, pagination,
  platform permission gates, and project-scoped visibility checks.
- `POST /runs/{run_id}/start` returns a run summary; it no longer loads
  execution details solely to return them to the project list.
- Keep the successful list-response convention, including for single-run
  queries and start mutations.

### Frontend migration

| Caller | Required data | Endpoint |
|---|---|---|
| `RunExecutionsPage` | Run summary, whole-run filter options/counts, and an initial compact execution window | `/runs/query`, `/runs/{run_id}/execution-filters/query`, `/runs/{run_id}/executions/query` |
| `ProjectRunsPage` | Run name, timestamps, and lifecycle state | `/runs/query` |
| `CreateRunPage` add-to-run flow | Run project, name, and closed state | `/runs/query` |
| `ProjectRunsPage` start action | Updated run lifecycle state | Summary response from `/runs/{run_id}/start` |
| `RunExecutionsPage` scrolling | Adjacent complete environment groups matching the applied filters | `/runs/{run_id}/executions/query` |
| `RunExecutionsPage` active-window synchronization | Visibility recheck and changed compact rows only | `/runs/{run_id}/executions/refresh` |
| Execution wizard | Full detail for one selected execution | `/executions/get` |

The dashboard links from its analytics response directly to a run and does
not query `/runs/query`; it requires no endpoint migration.

### Measurement follow-up

The supplied `/runs/query` aggregate is from before this contract change and
must not be treated as the new summary endpoint's latency. Capture request
timings and response sizes for both endpoints on runs with few and many
executions. The summary response size and query work should remain independent
of nested execution details.

### Compatibility and acceptance criteria

This changes the existing `/runs/query` response shape. Before release, check
for API consumers outside this repository; if any exist, coordinate their
migration or provide a deprecation window. Within this application, all
consumers have been migrated together.

The code paths now use the intended contracts: run lists and the add-to-run
flow use summaries, the execution page requests full nested data, start
actions update lifecycle state using a summary response, and both query
endpoints share access filtering and pagination. Runtime behavior and latency
still need validation against representative data.

## Execution page query/window refactor

The execution page now uses a compact paged query rather than
`/runs/with-executions/query`. Filter options and run-wide progress counts are
queried separately; applied row filters are evaluated server-side. The first
page targets 75 rows but does not split an environment group. The browser
retains the active window, fetches adjacent groups with cursors, and polls
only the retained IDs for visibility and revision changes. Wizard details
continue to load on demand from `/executions/get`. Timing analytics load in
the background after the initial page; environment analytics wait until the
Details panel is opened.

The original aggregate for `/runs/query` predates both the summary/detail API
split and this execution-page refactor. It cannot establish current latency
or component attribution. Measure options, first-page, and refresh payload
sizes and request durations separately on representative small and large
runs. Also capture browser time-to-first-row, filter readiness, render time,
database query/pool time, and request-logger load. In particular, verify
scroll anchoring and the cost of grouping/filter-option aggregation before
choosing a production refresh interval.

Implementation details and remaining acceptance checks are tracked in the
[execution page refactor plan](./execution_page_performance_refactor_plan.md).
