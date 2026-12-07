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
| `/analytics/runs/{run_id}/categories/query` | 244.95 (657.58; 116) | The SQL CTE/window query reads revision history, derives active intervals, filters completion dates, and aggregates statuses/categories in PostgreSQL ([service](../app/backend/services/test_execution/analytics.py)). | Python no longer groups each revision history. Measure query plans and database execution time on representative runs before considering a maintained aggregate/read model. |
| `/runs/query` | 420.73 (1,824.53; 169) | The run list is paginated, but each returned run expands to all its executions and nested test-case versions/statuses; execution detail is not separately paginated in this response ([service](../app/backend/services/test_execution/runs.py)). | Highest-priority improvement: offer a bounded or summary-only run-list response and fetch execution details separately or with explicit pagination. Check frontend usage before changing the default response contract. |
| `/analytics/runs/{run_id}/environments/query` | 474.70 (752.40; 26) | The SQL CTE/window query derives timing from revisions and groups latest JSONB environments/statuses in PostgreSQL ([service](../app/backend/services/test_execution/analytics.py)). | Highest recorded average, but the timing sample predates the SQL aggregation rewrite. Re-measure first; inspect query plans before considering indexes or a read model. |
| `/auth/login` | 559.05 (1,054.40; 15) | Password verification uses bcrypt, followed by session creation and commit ([service](../app/backend/services/identity/authentication.py), [password hasher](../app/utils/security/password.py)). Bcrypt's deliberate CPU cost is likely the main normal-path work. | No speed-up recommended without a security review of the password-hashing cost. Investigate the 14 ms minimum separately: it may represent an early rejection path rather than successful bcrypt verification. |

## Priorities

1. Review `/runs/query` response fan-out and consider an explicitly bounded
   list/detail split.
2. Re-measure the two run analytics paths at representative run sizes after
   the SQL aggregation rewrite; inspect query plans before changing the
   database design.
3. If the high maxima for `/users/me` and `/users/query` recur, capture SQL
   execution and connection-pool wait breakdowns before changing those
   handlers.

For the remaining routes, the supplied averages do not justify a code change.
