# 0002. SQLAlchemy Core + Alembic, SQLite or PostgreSQL, optimistic locking

- Status: Accepted
- Date: 2026-11-05

## Context

The prototype used `sqlite3` with one shared connection guarded by a process-wide lock. That cannot work across
processes or hosts, and two concurrent requests for the same session (double click, two tabs, a client retry)
could interleave. Existing installations have a `data/placement.db` that must keep working.

## Decision

- **SQLAlchemy 2.0 Core** (`placement.adapters.sql.SqlSessionRepository`) behind `AbstractSessionRepository`.
  One implementation serves SQLite (the default for local development) and PostgreSQL (`postgresql+psycopg://`,
  the default in `docker-compose.yml` and the only supported option with more than one replica). Core rather than
  the ORM: the model is three tables with explicit statements, and an identity map adds nothing.
- **Alembic** migrations ship inside the package and run with `placement-api migrate`, which the `migrate`
  service in docker-compose runs before the API starts. The baseline revision recognises a database created by
  the Streamlit app and upgrades it in place.
- **Optimistic locking.** Every write first runs
  `UPDATE sessions SET version = version + 1 ... WHERE version = :expected AND status = 'in_progress'`. If no row
  matches, the transaction rolls back and `ConcurrencyConflictError` (HTTP 409) is raised. The
  `(session_id, position)` primary key makes a duplicated answer impossible, and `(user_hash, attempt_no)` is
  unique, so two concurrent starts cannot share an attempt number (the start transaction retries).
- **SQLite specifics.** WAL, `busy_timeout = 5000`, `foreign_keys = ON`, and write transactions begin with
  `BEGIN IMMEDIATE`. With a deferred `BEGIN`, two writers can take a shared lock and then deadlock on the upgrade,
  which SQLite reports as `database is locked` at once, without honouring the busy timeout.
- **Time** is stored as `timestamptz` on PostgreSQL and as ISO 8601 UTC text on SQLite (the prototype's format).

## Consequences

- Concurrency is correct across threads, processes and replicas without distributed locks.
- A client that loses a race receives 409 and re-reads the session; the frontend does this automatically.
- SQLite remains single-node by nature. The docs say so, and the compose file uses PostgreSQL.
- `tests/test_sql_repository.py` runs every repository test against SQLite and, when
  `PLACEMENT_TEST_DATABASE_URL` is set (CI sets it), against PostgreSQL too, including racing writers and racing
  starts.
