# English Placement Test

A web-based English placement test that gives a **CEFR-aligned estimate** (A1–C2) in about 15 minutes. It measures
grammar, vocabulary and reading with an on-the-fly multistage adaptive test (3PL, EAP), and ends with a diagnostic
result card in Turkish (default) or English, downloadable as PDF or Markdown.

> This is a CEFR-aligned estimate, not an official certification. All item parameters are provisional expert
> estimates until they are calibrated with real response data. All 144 items are original.

## Architecture

```
 browser ──► web (Next.js, :3000) ──/api/*──► api (FastAPI, :8000, N replicas) ──► PostgreSQL / SQLite
              same-origin proxy                stateless: every request rebuilds
              UI, i18n, timer                  the test from the stored answers
```

| Layer | Where | Depends on |
|---|---|---|
| Domain: bank, engine (MST), scoring (3PL/EAP), exposure, report, i18n, PDF | `src/placement/` | nothing (pure Python) |
| Application services (use cases) | `src/placement/services/` | domain + ports in `placement.repositories` / `services.ports` |
| Driven adapters: SQLAlchemy repository, Alembic migrations, JWT tokens | `src/placement/adapters/` | ports |
| HTTP adapter: routes, schemas, RFC 7807 errors, logging, metrics | `src/placement_api/` | application services |
| Web frontend | `frontend/` | the API's OpenAPI contract and the exported strings |

Design decisions are recorded as ADRs in [docs/adr](docs/adr/README.md): layering and stateless replay (0001),
persistence and optimistic locking (0002), API contract and tokens (0003), observability (0004), frontend (0005),
removal of Streamlit and how its tests were migrated (0006), deployment and scaling (0007). Psychometric judgement
calls stay in [DECISIONS.md](DECISIONS.md).

## Quick start (Docker, one command)

```bash
docker compose up --build
```

Open http://localhost:3000. The stack is PostgreSQL, a one-shot `migrate` job, the API and the web server, started
in that order with health checks. The defaults are for local use only; for anything shared, copy `.env.example`
to `.env` and set every value (see [Deployment](#deployment)).

## Local development

Backend (Python 3.12+):

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
placement-api serve --migrate   # http://127.0.0.1:8000, docs at /api/docs, SQLite in data/placement.db
```

Frontend (Node 20.9+), in a second terminal:

```bash
cd frontend
npm ci
npm run dev                     # http://localhost:3000, proxies /api to API_ORIGIN (default http://127.0.0.1:8000)
```

## Checks

```bash
ruff check .                                       # lint
mypy                                               # strict type check of placement and placement_api
python tools/validate_bank.py                      # lint the item bank (exit 1 on any error)
pytest --cov=placement --cov=placement_api         # unit, service, repository and API integration tests
python tools/export_frontend_contract.py --check   # strings, test config and OpenAPI schema exported for the web
python tools/simulate.py --n 2000 --seed 42        # synthetic-examinee simulation (--length 40 for a longer test)
python tools/run_personas.py --lang en --seed 42   # three scripted personas through the HTTP API
python tools/e2e_smoke.py --base-url http://localhost:3000   # Playwright walk through the running stack
```

```bash
cd frontend
npm run typecheck && npm run lint && npm test && npm run build
npm run gen:api                                    # regenerate src/lib/api-schema.ts from openapi.json
```

Set `PLACEMENT_TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db` to run the repository tests against
PostgreSQL as well (CI does).

## Configuration

All settings are environment variables (an optional `.env` is read too).

| Variable | Default | Meaning |
|---|---|---|
| `PLACEMENT_ENVIRONMENT` | `development` | `production` refuses to start without `PLACEMENT_SECRET_KEY` |
| `PLACEMENT_DATABASE_URL` | `sqlite:///data/placement.db` | SQLite (one node) or `postgresql+psycopg://…` (any number of replicas) |
| `PLACEMENT_SECRET_KEY` | – | 64+ hex characters; email hashing and token signing. Same value on every replica |
| `PLACEMENT_KEY_FILE` | `data/secret.key` | Used only when no secret key is set (single node); created on first use |
| `PLACEMENT_ADMIN_PASSWORD` | – | Enables `/admin` and `/api/admin/*`; without it they do not exist |
| `PLACEMENT_AUTO_MIGRATE` | `false` | Run migrations at startup (development convenience) |
| `PLACEMENT_SESSION_IDLE_TTL_MINUTES` | `120` | Inactive tests close as `timeout` (410 on access) |
| `PLACEMENT_TOKEN_TTL_HOURS` | `24` | Lifetime of a session token |
| `PLACEMENT_EXPIRY_SWEEP_SECONDS` | `300` | Period of the in-process idle-session sweep (0 disables; `placement-api expire-idle` for cron) |
| `PLACEMENT_RATE_LIMIT_PER_MINUTE` | `30` | Starts and admin logins per client IP and process (0 disables) |
| `PLACEMENT_PROXY_HOPS` | `0` | Trusted proxies in front of the API (client IP from the right of `X-Forwarded-For`) |
| `PLACEMENT_CORS_ORIGINS` | `[]` | Only needed when a browser calls the API directly (the web proxy makes it same-origin) |
| `PLACEMENT_LOG_LEVEL` / `PLACEMENT_LOG_JSON` | `INFO` / `true` | structlog output |
| `PLACEMENT_METRICS_ENABLED` | `true` | Prometheus endpoint `/metrics` |
| `PLACEMENT_SEED` | – | Fixed base seed (attempt n uses base + n); for reproducible runs only |
| `PLACEMENT_ALLOW_FIXED_MODE` | `false` | Allows the non-adaptive fixed form (`mode: "fixed"`) |
| `PLACEMENT_ITEM_BANK_DIR` | `data/item_bank` | Location of the JSON item bank |
| `API_ORIGIN` (web) | `http://127.0.0.1:8000` | Where the web server proxies `/api/*` |

## HTTP API

OpenAPI: `/api/openapi.json`, interactive docs: `/api/docs`. Errors are `application/problem+json` with a stable
`code` (for example `stage-confirmation-required`, `session-expired`, `concurrent-modification`).

| Method | Path | |
|---|---|---|
| POST | `/api/test/start` | New test (201) or resume (200). 409 `resumable-session-exists` says how far an unfinished test got |
| GET | `/api/test/session/{id}` | State, served positions and the editable range; `ETag` |
| GET | `/api/test/question/{item_id}` | A served item: stem parts, passage, shuffled options with opaque ids |
| POST | `/api/test/answer` | Answer the current item or change one in the current part; idempotent; `If-Match` |
| POST | `/api/test/finish` | Close (`{"abandon": true}` stops early) |
| GET | `/api/test/result/{id}` · `/pdf` · `/markdown` | Result and card (`?lang=tr|en`) |
| POST / GET | `/api/admin/login` · `/sessions` · `/exposure` · `/export/{sessions,responses}.csv` | Operator surface |
| GET | `/healthz` · `/readyz` · `/metrics` · `/api/meta` | Liveness, readiness, Prometheus, public config |

## How the test works

**Design.**
- **Routing stage:** 10 items aimed at 1 A1, 2 A2, 3 B1, 3 B2 and 1 C1 anchor.
- **Re-estimation:** theta is re-estimated by EAP after each stage. The targeted stage aims at `theta − 0.31`, where
  an item with c = 0.25 is most informative; the refinement stage aims halfway between theta and the nearest cut.
- **Content balance:** each position first picks the slot kind (type/domain) furthest behind its quota. When the
  preferred choice is impossible the engine relaxes in a fixed, logged order: band fallback → other kind →
  oldest-seen repeat.
- **Going back:** answers can be changed within the current part (10 / 10 / 8 items). Ending a part asks for
  confirmation and then locks it, because the next part is chosen from the re-estimated ability. The server enforces
  the rule, not just the UI.
- **No repeats:** a user who retakes with the same email gets new items for 5 attempts (144-item bank).

**Scoring.** The headline is the level with the highest posterior probability; a result is borderline when theta
is within 0.30 × SE of a cut score; sub-skill bands need at least 5 items; strengths and focus areas rank skill
tags by observed minus expected correct answers.

## Validation

These outputs come from the 144-item bank. The simulation figures describe **the algorithm under idealised
assumptions, not real-world validity**.

### Gate 1: item bank validation (`python tools/validate_bank.py`)

```
level      cloze   error_id    reading  lexical_p  total
A1             7          6          5          6     24
A2             7          6          5          6     24
B1             7          5          8          4     24
B2             7          5          8          4     24
C1             7          7          5          5     24
C2             7          6          5          6     24
total  144 items, 14 passages
domains: grammar=56, reading=36, vocabulary=52
key is strictly longest option in 24% of items, shortest in 23%

OK: item bank passed all checks.
```

### Gate 2: tests

- **Python:** 198 tests (190 run on SQLite; 8 more run against PostgreSQL when `PLACEMENT_TEST_DATABASE_URL` is set,
  and passed against PostgreSQL 16 here), 95% line coverage of `placement` and `placement_api`; `mypy --strict`
  reports no issues in 42 source files. They cover the engine and scoring (unchanged), the SQL repository
  (lifecycle, legacy database upgrade, racing writers, racing starts), the application services (every navigation
  and resume rule), the HTTP API (auth, no key leakage, stage confirmation, locking, idempotency, `If-Match`,
  concurrency, expiry, rate limiting, admin, metrics, JSON logs without emails), the CLI and the frontend contract.
- **Frontend:** 18 Vitest tests (formatter, navigator rules, API client retries and errors, drift-free timer, the
  test screen's confirmation, locking and back-and-change flows), `tsc` strict and type-aware ESLint.
- **End to end:** `tools/e2e_smoke.py` passed against `next start` + `placement-api` on SQLite and against
  `docker compose` on PostgreSQL, also with the API scaled to 3 replicas. Screenshots: `docs/screenshots/web/`.

### Gate 3: simulation (`python tools/simulate.py --n 2000 --seed 42`)

The output is byte-for-byte the same as before the refactor. The full output is in `docs/simulation_28.txt`.

```
## ideal (n = 2000)
exact CEFR agreement     62.5%
within one level         99.1%
mean SE                  0.483
RMSE of theta            0.512
labelled borderline      28.6%

## misspecified (n = 2000)      [true b = stored b + U(-0.5, 0.5), true a ~ U(0.7, 1.4)]
exact CEFR agreement     60.1%
within one level         98.7%

## oracle ceiling (n = 2000)    [every item exactly at the examinee's information peak]
exact CEFR agreement     63.9%
within one level         99.4%

## retakes: 200 examinees x 3 consecutive attempts: 0 repeated items in every attempt

GATE within-one-level >= 95% (ideal): 99.1% -> PASS
```

A 40-item run (`--length 40`, no code change) gives 66.4% exact and 99.6% within one level against a 65.7%
oracle ceiling (`docs/simulation_40.txt`). Length, not routing, limits accuracy: 28 items give an SE of about
0.47 even with perfect targeting.

### Gate 4: personas through the API (`python tools/run_personas.py --seed 42`)

Three simulated learners answer with the 3PL probability for their true ability, through the same HTTP requests
the frontend sends:

```
A2-like: true theta -1.5 -> headline A2 (28 answers)
B2-like: true theta +0.5 -> headline B2 (28 answers)
C1-like: true theta +1.5 -> headline C1 (28 answers)
```

The result cards are in [docs/run_through_en.md](docs/run_through_en.md) and
[docs/run_through_tr.md](docs/run_through_tr.md). Run through the old Streamlit app with the same seeds, they are
byte-for-byte identical (ADR 0006), which is the evidence that the refactor did not change behaviour.

## Deployment

- **Images:** `Dockerfile` (API: multi-stage, non-root, `placement-api serve`) and `frontend/Dockerfile`
  (Next.js standalone, non-root). Both have health checks.
- **Database:** PostgreSQL for anything beyond a single node; run `placement-api migrate` once per release before
  the new API version starts (the compose file does this with the `migrate` service).
- **Secrets:** set `PLACEMENT_SECRET_KEY` (`python -c "import secrets; print(secrets.token_hex(32))"`), identical on
  every replica, plus `POSTGRES_PASSWORD` and `PLACEMENT_ADMIN_PASSWORD` if the admin page is wanted.
- **Scaling:** the API is stateless; add replicas behind a load balancer. The web tier is stateless as well. Put a
  reverse proxy or ingress in front of the web tier that *overwrites* `X-Forwarded-For` (see ADR 0007), and expose
  `/metrics` only to Prometheus.
- **Existing Streamlit data:** point `PLACEMENT_DATABASE_URL` at the old `data/placement.db` and keep
  `data/secret.key` (or set its hex value as `PLACEMENT_SECRET_KEY`); the baseline migration upgrades the file in
  place, and returning users keep their no-repeat history.

## Limitations

- **Provisional parameters.** Every difficulty is an expert estimate (CEFR anchor ± 0.3), and every item uses
  a = 1.0 and c = 0.25. Nothing has been calibrated against real responses (see `docs/EXTENSIONS.md` §d).
- **Simulation-only evidence** for accuracy; real examinees and testlet effects will lower agreement.
- **Precision.** 28 four-option items cannot reach 70% exact CEFR agreement even in theory (oracle 63.9%).
- **Bank size.** New items for 5 attempts per email; from the 6th on, the oldest-seen items are reused (logged).
- **Identity.** The email is pseudonymised (keyed hash), not verified. A test can be resumed only by the browser
  that holds its token; starting a new test with someone else's email ends their unfinished one.
- **Rate limits** are per process; a global limit belongs in the gateway.
- **Not measured:** listening, speaking and writing.

## Repository layout

```
src/placement/             domain (bank, engine, scoring, exposure, report, i18n, pdf), errors, security
src/placement/services/    application services (TestService, AdminService) and their ports
src/placement/adapters/    SQLAlchemy repository, Alembic migrations, JWT codec
src/placement_api/         FastAPI app, routes, schemas, problem details, logging, metrics, CLI
frontend/                  Next.js app (src/app, src/components, src/lib, src/i18n)
data/item_bank/            a1.json … c2.json, passages.json
tools/                     validate_bank, simulate, run_personas, export_frontend_contract, e2e_smoke
tests/                     pytest suite
docs/                      ADRs, EXTENSIONS, ITEM_AUDIT, simulation and run-through outputs, screenshots
DECISIONS.md               psychometric and product judgement calls with reasons
```

## License

MIT; see `LICENSE`. The bundled DejaVu fonts keep their own license (`src/placement/fonts/LICENSE_DEJAVU`).
