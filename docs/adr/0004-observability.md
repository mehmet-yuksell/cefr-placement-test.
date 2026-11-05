# 0004. Structured logs, Prometheus metrics and health probes

- Status: Accepted
- Date: 2026-11-05

## Context

Plain `print`-style logs and no metrics make a multi-replica service impossible to operate: a failed request
cannot be traced, and exposure, completion rates or ability distributions cannot be watched.

## Decision

- **Logs.** `structlog`, one JSON object per line on stdout (console rendering with `PLACEMENT_LOG_JSON=false`).
  The request middleware binds `request_id` (taken from a well-formed `X-Request-ID` header or generated, and
  echoed in the response), and the services bind `session_id`, `attempt_no`, `stage` and a 12-character
  `user_hash` prefix. Standard-library loggers (uvicorn, SQLAlchemy, Alembic) use the same renderer. Uvicorn's
  own access log is replaced by one `request` line with the route template, status and duration. Emails and
  tokens are never logged; a test asserts it.
- **Metrics** (`/metrics`, one registry per app instance):
  - `placement_test_duration_seconds{status}` (histogram, start to close),
  - `placement_item_exposure_total{item_id}` (counter, first answers only),
  - `placement_theta_distribution` (histogram of final EAP theta),
  - `placement_session_status_total{status}` (counter: completed, abandoned, timeout),
  - plus `placement_sessions_started_total{mode,resumed}`, `placement_answer_changes_total`,
    `placement_http_requests_total{method,route,status}` and `placement_http_request_duration_seconds`.
  HTTP labels use the route template (`/api/test/session/{session_id}`), never the raw path, so cardinality is
  bounded. Item ids are bounded by the bank (144).
- **Probes.** `/healthz` checks only that the process answers (liveness). `/readyz` runs `SELECT 1` and checks
  that the bank is loaded, and returns 503 otherwise, so a replica that loses its database leaves the load
  balancer without being restarted.
- Domain events reach metrics through the `Telemetry` port, so the application layer does not import
  `prometheus_client`.

## Consequences

- Run one worker process per container (`placement-api serve` does) and scale with replicas, so per-process
  metrics stay correct without the Prometheus multiprocess mode.
- `timeout` sessions closed by the periodic sweep are counted, but they add no duration or theta observation
  (they have no meaningful end time).
