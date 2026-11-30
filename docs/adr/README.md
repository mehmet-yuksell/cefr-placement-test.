# Architecture decision records

Each record states one decision, the context that forced it, the options considered and the consequences.
Records are immutable once accepted; a later record supersedes an earlier one instead of editing it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-hexagonal-core-and-stateless-replay.md) | Hexagonal layering; sessions rebuilt from stored answers on every request | Accepted |
| [0002](0002-sql-persistence-and-optimistic-locking.md) | SQLAlchemy Core + Alembic, SQLite or PostgreSQL, optimistic locking | Accepted |
| [0003](0003-http-api-contract-and-session-tokens.md) | REST contract, RFC 7807 problems, revocable JWT session tokens | Accepted |
| [0004](0004-observability.md) | structlog JSON logs, Prometheus metrics, liveness/readiness probes | Accepted |
| [0005](0005-web-frontend.md) | Next.js frontend, same-origin proxy, generated strings and API types | Accepted |
| [0006](0006-streamlit-removal-and-test-migration.md) | Remove Streamlit; migrate every guarantee of its tests; prove equivalence | Accepted |
| [0007](0007-deployment-and-scaling.md) | Non-root images, migrations as a release step, stateless horizontal scaling | Accepted |
| [0008](0008-redis-rate-limiting-and-share-tokens.md) | Redis for shared rate limits; signed, revocable share ids | Accepted |
| [0009](0009-no-email-optional-google-and-web-release.md) | No email; optional Google sign-in; offline rule lifted for the web release | Accepted |
| [0010](0010-free-navigation-with-frozen-routing.md) | Free navigation: no locked parts, routing frozen when a part ends | Accepted |
| [0011](0011-linear-form-by-default.md) | Every question open from the start: a random linear form by default | Accepted |
