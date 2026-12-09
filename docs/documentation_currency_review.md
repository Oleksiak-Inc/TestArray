# Documentation currency review

Broadly reviewed against the repository contents on 2026-12-05; the proposed
execution assignee handoff entry was added on 2026-12-07. This covers the
Markdown files listed here, including this report.

“Up-to-date” means the document's stated purpose and material claims agree
with the current code, or that it clearly labels itself as historical.
“Needs review” means it contains material drift, its detailed claims have not
been revalidated, or it intentionally combines current behavior with design
guidance. “Good material” assesses usefulness as a description of the current
program, not whether the document is useful for another purpose.

| Document | Currency / validity against code | Good material for describing current program state? | Comment | Proposition / applied change |
|---|---|---|---|---|
| [`AGENTS.md`](../AGENTS.md) | Up-to-date | No — it describes repository working instructions, not the application. | Active contributor guidance; it is not product documentation. | Keep as contributor instructions; do not expand it into application documentation. |
| [`README.md`](../README.md) | Up-to-date | Yes — useful whole-application overview and setup guide. | Introduces the frontend, backend, logger, and database; summarizes implemented workflows and current gaps; and explains the Compose `.env` setup before startup. | Reframed the title and introduction around the full application, added a dedicated Compose environment preparation step, linked the Compose `.env.example`, and clarified how it differs from `.env.development.example` for direct backend/logger runs. |
| [`docs/architecture.md`](./architecture.md) | Up-to-date | Yes — good cross-cutting overview. | Its API/service boundaries, query conventions, startup behavior, and distinction between implementation and design are consistent with the current structure. | Keep as the architectural landing page; periodically verify the “complete” refactor steps and source links, and avoid duplicating domain-specific behavior here. |
| [`docs/architecture_identity.md`](./architecture_identity.md) | Up-to-date | Yes — good domain reference. | Account activation, current-user permissions, group membership replacement, and code-defined platform groups match the documented API and bootstrap design. | Keep the current contract; maintain the account lifecycle and API description as identity workflows change. |
| [`docs/architecture_projects.md`](./architecture_projects.md) | Up-to-date | Yes — good domain reference. | Client/project creation, membership operations, scoped authorization, and seeded roles align with the current architecture and API. | Keep as-is; maintain the permission/role tables when bootstrap definitions or endpoints change. |
| [`docs/architecture_security.md`](./architecture_security.md) | Up-to-date | Yes — good security-model overview. | Session-cookie behavior and the separation between platform gates and project-scoped permissions match the current code paths. | Keep as-is; link request logging/session correlation here only if it becomes part of the security or operational contract. |
| [`docs/architecture_test_catalog.md`](./architecture_test_catalog.md) | Up-to-date | Yes — good current catalog contract. | Its suite → category → case ownership, visibility, draft/version lifecycle, and fork behavior are represented in current catalog models and services. | Keep as the source of truth; review filter names, lifecycle constraints, and route examples alongside catalog API changes. |
| [`docs/architecture_test_execution.md`](./architecture_test_execution.md) | Up-to-date | Yes — good current execution reference. | The revision model, explicit completion, attachment sequencing, and documented execution routes are present in the backend and frontend. | Keep as the source of truth; verify its permission table and lifecycle/locking details when execution operations change. |
| [`docs/refactor_execution_assignee_handoff.md`](./refactor_execution_assignee_handoff.md) | Up-to-date as an implementation record | No — it records a focused behavior refactor rather than the whole current program. | Documents the rationale and implemented paused-execution assignee handoff; current behavior is also reflected in the execution architecture and frontend flow guides. | Implemented paused reassignment and current-assignee resume; retained this document as the rationale and implementation record. |
| [`docs/backend_api_schema_service_inventory.md`](./backend_api_schema_service_inventory.md) | Needs review — historical audit, not a current audit | Partial — useful audit history, not a dependable current inventory without revalidation. | Its dated notice now clarifies that the per-file findings and counts have not been comprehensively rechecked. | Added a point-in-time warning and review date. Re-audit every row before relying on it as a current inventory. |
| [`docs/frontend/frontend_flow.md`](./frontend/frontend_flow.md) | Needs review — current route map plus design guidance | Partial — useful overview of flows, but not every UI detail has been checked against the shipped interface. | The route table and catalog-creation description were corrected, and the document now distinguishes current behavior from design targets and historical milestones. Detailed interface descriptions still warrant component-by-component comparison. | Added an implementation-status note, aligned routes with `App.js`, corrected suite creation, marked style guidance and delivery order as design/history, and removed settled decisions. Revisit detailed UI claims when screens change. |
| [`docs/historical_refactor_designs.md`](./historical_refactor_designs.md) | Up-to-date as a historical archive | No — it is explicitly not the current behavior contract. | It consolidates the implemented execution/catalog refactor records and the superseded suite-creation plans, with a status for each. Source material is retained; current contracts remain in the architecture guides. | Merged the four old refactor/design documents into one archive, added per-document status, and replaced the former individual files with this single archive. |
| [`docs/platform_administration_design.md`](./platform_administration_design.md) | Up-to-date | Partial — useful implementation and policy reference, rather than a concise application overview. | API gates, bootstrap, audits, and atomic group replacement reflect the implementation. | Corrected the contradictory wizard text to state that the UI sends one complete group-set replacement request. Keep policy, recommendations, and implemented behavior clearly distinguished. |
| [`docs/request_logging_design.md`](./request_logging_design.md) | Up-to-date | Yes — useful operational design and implementation reference. | Middleware, session correlation, durable logger acknowledgement, bounded delivery, and outage behavior are implemented; retention and query/metrics remain follow-up work. | Renamed the proposed flow as implemented architecture and replaced completed setup steps with explicit remaining work. |
| [`docs/documentation_currency_review.md`](./documentation_currency_review.md) | Up-to-date | Yes — index of document currency and usefulness. | This is an assessment, not an implementation contract; revisit its statuses when the code or listed documents change. | Maintain the table after documentation or code changes and date future reviews. |
| [`docs/backend_api_reference.md`](./backend_api_reference.md) | Up-to-date as a route index | Yes — useful route discovery, with exact schemas delegated to OpenAPI. | Indexes implemented route groups and platform gates; project-scoped checks are linked to the domain guides. It does not duplicate request/response field definitions. | Added a concise route index and linked it from the README. Keep route names and gates aligned with router changes; OpenAPI remains schema authority. |
| [`docs/backend_operations.md`](./backend_operations.md) | Up-to-date as a current Compose-oriented guide | Yes — useful operational starting point, not a complete production runbook. | Describes current configuration inputs/defaults, local lifecycle, bootstrap, health/logging behavior, and separate DB/upload backup concerns; calls out procedures not automated or not yet specified. | Added configuration tables and operational boundaries; extend with deployment-specific procedures only after they are confirmed. |
| [`docs/database_migrations.md`](./database_migrations.md) | Up-to-date as a migration status guide | Yes — useful guide to the checked-in chain and known authority limitation. | Lists declared revision parents and explicit caution from architecture docs that Alembic may lag models. It avoids claiming that a particular database is at head or that models and migrations are aligned. | Added migration metadata, inspection/apply guidance, and the known uncertainty around the initial migration; confirm policy before treating migrations as production authority. |

## Suggested reading order

For the current product contract, start with the backend
[architecture overview](./architecture.md) and its identity, security,
projects, test catalog, and test execution guides. The frontend flow combines
implemented behavior with UX guidance. Use the
[historical refactor and design archive](./historical_refactor_designs.md)
only for rationale and history, not as the current implementation
specification.

## Backend documentation coverage

The backend's implemented identity, project, catalog, execution, security,
platform-administration, and request-logging behavior is represented across
the domain architecture documents, API route index, and README. The
operations and migration guides describe current repository mechanisms while
also marking areas where deployment policy is not established. These
documentation gaps do not imply that corresponding runtime capabilities are
absent.
