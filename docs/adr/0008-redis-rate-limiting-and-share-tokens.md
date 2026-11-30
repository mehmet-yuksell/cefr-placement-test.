# 0008. Redis for shared rate limits; signed, revocable share ids

- Status: Accepted
- Date: 2026-11-30
- Refines: ADR 0003 (API contract), ADR 0007 (deployment and scaling)

## Context

With several API replicas the in-process rate limiter allowed `replicas x limit` requests per client. Results also
needed a way to be shown to third parties (a teacher, an employer) without exposing the session, the answers or the
test-taker, and without a link that can never be taken back.

## Decision

**Rate limiting.**
- A `RateLimiter` protocol with two implementations. `RedisSlidingWindowLimiter` (used when `PLACEMENT_REDIS_URL`
  is set) keeps one sorted set per client key; a Lua script prunes, counts and adds in one atomic step and takes the
  time from the Redis server, so replicas with skewed clocks share one window. Keys expire with the window.
- Redis is a dependency of the limiter only. Any Redis error falls back to the in-memory limiter for 30 seconds
  with one WARNING per outage; redis-py retries are disabled (they turned one failure into 7 seconds of latency).
  `/readyz` reports the backend but never fails because of Redis.
- Not stored in Redis: sessions or the item bank. Sessions stay in the database and are rebuilt per request
  (ADR 0001) with optimistic locking (ADR 0002); caching them would add a second, mutable source of truth.

**Share ids.**
- `share_id` = 16 random bytes + 12-byte HMAC-SHA256 tag of those bytes (key derived from `PLACEMENT_SECRET_KEY`),
  base64url, 38 characters. The id is opaque and unguessable; a forged or damaged id fails the constant-time tag
  check before the database is touched. The `shares` table (migration 0005) links ids to sessions and records
  `revoked_at`; revoked, unknown and forged ids all give the same 404.
- Sharing needs explicit consent and a completed, scored session; one active share per result.
- `GET /api/verify/{share_id}` returns only level, level group, scaled score, domain bands, completion date, test
  version and the "estimate, not a certificate, identity not verified" notice; responses are `no-store`.

## Options considered

- *Stateless signed tokens that carry the result* (no table): not revocable without a blocklist, and the result
  would travel in the URL.
- *Random ids without a signature*: equally unguessable, but every malformed or forged id would cost a database
  lookup; the tag makes rejection free.
- *Rate limiting at the gateway only*: correct for production, but the service would have no protection when run
  without one; both layers are kept.

## Consequences

- `docker compose` runs `redis:7-alpine` (health-checked, unpublished, no persistence). Verified: one window shared
  by three limiter instances on a real Redis 7, and the e2e run on the compose stack writes its windows to Redis.
- **The ADR 0007 caveat still holds:** the limiter keys on the client address. In the compose stack every browser
  request reaches the API through the web container, which forwards the Docker gateway address
  (`172.18.0.1` in the e2e run), so all local users share one window. Production needs an edge proxy that
  overwrites `X-Forwarded-For`, with `PLACEMENT_PROXY_HOPS` counting it.
- Rotating `PLACEMENT_SECRET_KEY` invalidates every share link (and every session token); this is intended.
