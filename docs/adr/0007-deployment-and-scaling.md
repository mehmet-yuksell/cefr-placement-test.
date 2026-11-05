# 0007. Containers, migrations as a release step, and horizontal scaling

- Status: Accepted
- Date: 2026-11-05

## Context

The service must run locally with one command and scale out in production without sticky sessions or data loss.

## Decision

- **Images.** `Dockerfile` builds the API as a wheel in a build stage and installs it into a slim runtime stage
  running as an unprivileged user (uid 10001). The item bank is copied in and located via
  `PLACEMENT_ITEM_BANK_DIR`, so the installed package does not depend on the source tree. `frontend/Dockerfile`
  builds the Next.js standalone server and runs it as `node`. Both define health checks.
- **Compose** (`docker-compose.yml`): `db` (PostgreSQL 16, health-checked) → `migrate` (one-shot
  `placement-api migrate`) → `api` (healthy when `/readyz` passes) → `web` (published on `WEB_PORT`, default 3000).
  The API port is not published; only the web proxy reaches it.
- **Migrations are a release step**, not something each replica does at startup: concurrent replicas would race
  on DDL. `PLACEMENT_AUTO_MIGRATE` exists for single-process development only.
- **Scaling.** Because each request rebuilds its session from the database (ADR 0001) and writes with optimistic
  locking (ADR 0002), replicas need no coordination. Verified with `docker compose up --scale api=3`: one complete
  test (58 requests) sent round-robin across the three replicas, about 20 requests each, finished correctly.
- **Secrets.** Every API replica must share `PLACEMENT_SECRET_KEY`; production refuses to start without it.

## Caveats found during verification

- **Load distribution.** Node's HTTP client keeps connections alive, so the web tier tends to stay on whichever API
  replica it first connected to when Docker DNS is the only "balancer". The e2e run with three replicas sent every
  request to one of them. Correctness is unaffected, but in production the API should sit behind a real L4/L7
  balancer (a Kubernetes Service, an nginx/Traefik upstream or a cloud load balancer), not DNS round-robin.
- **Client IP for rate limiting.** Next.js adds `X-Forwarded-For` only when the incoming request has none, so a
  browser that sends the header itself controls it. The API reads the address from the right of the header
  (`PLACEMENT_PROXY_HOPS`), which is only trustworthy when an edge proxy in front of the web tier *overwrites*
  the header (for example nginx `proxy_set_header X-Forwarded-For $remote_addr;`) and `PLACEMENT_PROXY_HOPS`
  counts that hop. Without such an edge proxy, a client can spread its requests over many rate-limit buckets.
  The limiter is a per-process safety net anyway; enforce real limits at the gateway.
- `/metrics` is served on the API port and must not be exposed publicly; the web proxy forwards only `/api/*`.

## Consequences

- `docker compose up --build` is the whole local setup. CI builds and starts the same stack and runs the browser
  smoke test against it.
- Production needs, outside this repository: an edge proxy or ingress with TLS, a managed PostgreSQL with backups,
  a secret store for `PLACEMENT_SECRET_KEY`, and Prometheus scraping each replica.
