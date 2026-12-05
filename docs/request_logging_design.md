# API request logging design

## Goal

Record API request method, matched route, authenticated session, response
status, and elapsed time so a separate logging API or analytics process can
query events and calculate metrics. Request logging is operational telemetry;
it is not a replacement for domain audit records.

Request completion depends on durable acceptance of its event. The API waits
for an acknowledgement from the logging service or durable message broker
before releasing the response to the caller. This adds latency and makes
logging availability part of API availability, in exchange for more reliable
event delivery.

## Current implementation

- The backend is a FastAPI application created by `create_app()` in
  [`app/backend/__init__.py`](../app/backend/__init__.py). Application-wide
  middleware belongs there.
- Routes are included beneath the configured API prefix. The API router is
  assembled in [`app/backend/api/__init__.py`](../app/backend/api/__init__.py).
- Protected routes normally pass through `has_permission()`, which depends on
  `validate_session()` before checking a platform permission. Session
  validation is also used directly by the current-session endpoint.
- The session secret is an HTTP-only cookie. The database stores its hash in
  [`Sessions.token`](../app/database/model/security/sessions.py), and
  deactivation is represented by setting `ended_at`.
- `SessionValidationResponse` currently exposes `user_id` and `valid`, but
  not the database session ID. Returning the session ID in this response
  would also expose it through the current-session API response, so request
  logging should not rely on adding it to that response schema.
- Alembic manages backend database schema changes. The API currently uses
  SQLAlchemy sessions through `get_db()`.
- The request logger is a separate FastAPI app in
  [`app/logger_service.py`](../app/logger_service.py), deployed as its own
  Compose service. It writes to the `request_events` table in the same
  PostgreSQL database used by the backend; the table is separate, but the
  database server is shared.

## Proposed flow

1. **Request middleware starts timing.** For each HTTP request in the API
   scope, record a monotonic start time and a request ID. Do not retain or
   log the request body or credential headers.
2. **Session validation attaches identity.** After finding a valid session,
   `validate_session()` places its database `session_id` on
   `request.state`. This is request-local metadata, not a response field.
   The route's existing permission check continues to use `user_id`; it does
   not gain a logging responsibility.
3. **Middleware prepares the event.** When the endpoint response is ready to
   start, it builds an event from the matched route template, HTTP method,
   response status, API processing duration, timestamp, request ID, and
   optional validated session ID.
4. **The logger commits the event.** Middleware posts the event to the
   internal logger service using a shared secret and waits for its response.
   The logger commits to `request_events` before acknowledging. The API
   response is held until that durable acknowledgement arrives. Delivery uses
   bounded timeouts and retries; `request_id` makes retries idempotent.
5. **Metrics/query access is separate follow-up work.** The logger currently
   has authenticated ingestion and a health endpoint. A read/metrics API for
   querying stored events is not implemented yet.

This keeps session verification authoritative for identity while keeping
event creation and storage outside the permission validator.

## Event shape

Initial event fields:

| Field | Meaning |
|---|---|
| `request_id` | Unique identifier for this request, useful for tracing and deduplication |
| `occurred_at` | UTC time the request started |
| `method` | HTTP method |
| `route` | Matched route template, such as `/projects/{client_id}` |
| `status_code` | Final HTTP response status |
| `duration_ms` | API processing time until the response is ready, before waiting for durable logging acknowledgement |
| `logger_duration_ms` | Logger-service time from receipt through executing the insert statement, measured separately from API processing; excludes transaction commit and network acknowledgement |
| `session_id` | Validated `Sessions.id`, or `null` if no valid session was established |

Use the route template rather than a concrete URL so path parameters do not
create high-cardinality metrics or inadvertently record caller-supplied
identifiers. When routing does not produce a route template, record
`UNMATCHED` rather than the concrete path.

Do not include the raw session secret, its hash, cookies, authorization
headers, request bodies, passwords, or other credential material. The
session ID is an internal database identifier and should be treated as
restricted operational data; it is for joining to the session record, not a
credential. Do not include IP addresses by default; add them only if there is
a defined operational need and retention/access controls.

## Identity and endpoint behavior

- A valid session ID is attached only after `SessionService.validate()` has
  found an active session. Invalid, missing, and expired credentials produce
  an event with `session_id = null`.
- A request can have a validated session but still receive `403` from
  `has_permission()`. Its log should retain the validated session ID and
  record the denied response.
- Login has no previously validated session. Failed login events therefore
  have no session ID. For a successful login, associating the newly created
  session with that login event is optional follow-up work; it should be set
  explicitly by the login handler after session creation, not inferred from
  the submitted cookie.
- Logout currently revokes a session directly rather than using
  `validate_session()`. If logout events need the revoked session ID, the
  logout handler should attach the ID from the session it successfully
  revoked. Requests that fail before identifying a session remain unlinked.
- Requests outside the API scope, such as documentation assets, can be
  excluded. Unmatched API paths use the `UNMATCHED` route value; logger
  health/readiness requests are outside the API prefix and are not logged.

## Delivery, reliability, and outage behavior

The API waits for durable acceptance of each event. This can add network and
broker latency to requests, and a logging outage can reduce API availability.
That tradeoff is intentional: if an event cannot be durably accepted within
a configured timeout, the API **fails closed** and does not release the
normal response. Return a clear service-unavailable response and include the
request ID so the failure can be correlated without exposing event contents.
Never wait indefinitely.

The recorded `duration_ms` measures API processing through response
preparation and excludes the additional wait for logging acknowledgement.
`logger_duration_ms` is measured inside the logger service from receipt until
the insert statement has executed; it reflects logger-side processing, not
the full round trip. The backend waits for the transaction to commit before
releasing the response, so caller-observed latency also includes commit and
network acknowledgement time. If measuring the exact total wait per request
is needed later, add a separate sender-side acknowledgement metric; it cannot
be known by the logger before it replies. If the logging system is
unavailable, the event may not be recorded at all, even though the API
returns a service-unavailable response.

The logger acknowledges only after its database transaction commits, not
merely after receiving the event in memory. PostgreSQL's unique request ID
and conflict-safe insert provide idempotency for retries. The current
implementation has bounded HTTP timeouts and retries; event storage shares
the backend's PostgreSQL availability and is not isolated on a separate
database server.

Failing closed after endpoint execution has an important consequence: the
endpoint may already have committed a business-side change when logging
times out, while the caller receives an error and may retry. This can create
ambiguous outcomes for non-idempotent operations. The implementation must
surface this behavior in the API contract and prioritize idempotency for
mutating requests. If atomicity between a business change and its log event
becomes mandatory, evaluate a transactional outbox; it adds database work
and couples event creation to the business transaction, but can avoid
committing a mutation without a durable event.

Do not silently drop events when delivery is unavailable. Track delivery
failures, retries, and timeout rates through operational diagnostics, without
logging credentials or event payloads. FastAPI background tasks and
process-local queues are not the durability boundary.

## Implementation outline

1. Add request-scoped session identity to `validate_session()` without
   changing `SessionValidationResponse` or public API response shapes. The
   direct call from the current-session route must pass its `Request` as
   well.
2. Return `Sessions.id` from the internal session lookup (or otherwise make
   it available to the validator) while preserving the existing
   authentication behavior.
3. Add API-scoped middleware in `create_app()` to time requests, capture the
   final status and route template, and create the event after response
   completion.
4. Configure `REQUEST_LOGGER_TOKEN` consistently for the backend and logger,
   and set `REQUEST_LOGGER_URL` when running outside Compose.
5. Define retention policy and implement a read/metrics API for authorized
   querying; neither is included in this ingestion implementation.
6. Add tests for route-template logging, duration/status capture, identity
   on valid sessions and `403` responses, anonymous/invalid sessions,
   successful durable acknowledgement, correct independent measurement of
   API and logger durations, duplicate delivery, logging-service
   timeout/unavailability, and response behavior when logging fails.

## Related documentation

- [Security architecture](./architecture_security.md) describes the existing
  session and authorization flow.
- [Backend architecture](./architecture.md) describes the application
  layers and data model.
