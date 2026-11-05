# 0001. Hexagonal layering; sessions rebuilt from stored answers on every request

- Status: Accepted
- Date: 2026-11-05

## Context

The prototype was a single Streamlit process. The engine state of a running test (`TestState`) lived in the
Streamlit session (process memory), and the UI called the engine, scoring and SQLite directly. That ties a
test-taker to one process: a restart, a deploy or a second replica loses or splits the test, and the business
rules cannot be reused by another interface.

The psychometric core (`engine.py`, `scoring.py`, `bank.py`, `config.py`) is the valuable, validated part and must
not change behaviour (cut scores, 3PL/EAP, stage routing, content balancing, exposure control).

## Decision

1. **Layers.**
   - *Domain* (`placement.engine`, `scoring`, `bank`, `config`, `exposure`, `models`, `report`, `i18n`, `pdf`):
     pure, framework- and database-free. Unchanged apart from type annotations.
   - *Application* (`placement.services`): the use cases (`TestService`, `AdminService`). They depend only on
     ports: `AbstractSessionRepository`, `AbstractItemRepository` (`placement.repositories`), `TokenCodec`,
     `Clock` and `Telemetry` (`placement.services.ports`).
   - *Driven adapters* (`placement.adapters`): SQLAlchemy repository, Alembic migrations, JWT codec.
   - *Driving adapter* (`placement_api`, see ADR 0003): FastAPI. It only translates HTTP to use cases.
   - Errors are domain exceptions (`placement.errors`) with stable codes; the HTTP adapter maps them to statuses.
2. **No in-memory session state.** Every request loads the session row and its answers and rebuilds the engine
   state with `engine.replay`, which is deterministic for a given seed, prior exposure and answers. The source of
   truth is the `responses` table. Measured cost: about 3 ms for a full 28-item test.
3. **Correctness is recomputed from the chosen option** against the current bank on replay, as the Streamlit app
   did, so an item's version bump never breaks a resume. A removed item makes an unfinished session
   unrecoverable (HTTP 409) rather than silently wrong.

## Options considered

- *Serialise `TestState` after each answer and load it back.* About 3 ms faster, but it creates a second source of
  truth that can disagree with the answers and must be migrated whenever `TestState` changes.
- *Sticky sessions at the load balancer with in-memory state.* Simple, but losing a replica still loses tests and
  rolling deploys need draining.

## Consequences

- Any replica can serve any request; scaling out means adding replicas behind a load balancer.
- An acknowledged answer is never lost: it is committed before the response is sent.
- Each request does a few small queries plus the replay, far below network latency at the measured cost.
- The engine's determinism is now a load-bearing contract. `tests/test_services.py` asserts that a reload
  reproduces the same items and answers, and the regenerated `docs/simulation_28.txt` must not change.
