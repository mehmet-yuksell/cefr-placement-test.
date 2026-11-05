# Architecture decision records

Each record states one decision, the context that forced it, the options considered and the consequences.
Records are immutable once accepted; a later record supersedes an earlier one instead of editing it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-hexagonal-core-and-stateless-replay.md) | Hexagonal layering; sessions rebuilt from stored answers on every request | Accepted |
| [0002](0002-sql-persistence-and-optimistic-locking.md) | SQLAlchemy Core + Alembic, SQLite or PostgreSQL, optimistic locking | Accepted |
