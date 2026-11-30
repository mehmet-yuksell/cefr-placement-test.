# English Placement Test

A web-based English placement test that gives a **CEFR-aligned estimate** (A1–C2) in about 15 minutes. It measures
grammar, vocabulary and reading with 28 items scored by 3PL/EAP. By default every test-taker gets their own
randomly assembled form, easy to hard, with every question open from the start; an on-the-fly multistage adaptive
form is available as a setting (`PLACEMENT_TEST_MODE=adaptive`). It ends with a diagnostic result card in Turkish
(default) or English, downloadable as PDF or Markdown.

> This is a CEFR-aligned estimate, not an official certification. All item parameters are provisional expert
> estimates until they are calibrated with real response data. All 144 items are original.

## Türkçe özet

İngilizce seviyenizi (A1–C2) yaklaşık 15 dakikada tahmin eden, yanıtlara göre uyarlanan bir web testi. Sonuç resmî bir
sertifika değil, CEFR ile hizalanmış bir tahmindir.

- **Çalıştırma:** `docker compose up --build`, ardından http://localhost:3000. Yığın: PostgreSQL, Redis, göç işi, API
  (FastAPI) ve web (Next.js).
- **Ne ölçülür:** dilbilgisi, kelime ve okuma. Dinleme modülü altyapısı hazır ama varsayılan olarak kapalı
  (`PLACEMENT_LISTENING_ENABLED`); gerçek ses kayıtları ve dinleme soruları henüz yok.
- **Sınav ekranı:** 28 sorunun hepsi baştan açık; istenen soruya (ör. 28'e, sonra 2'ye) istenen zaman gidilir,
  soru atlanır, cevap test bitene kadar değiştirilir (ADR 0011). Her teste özel, kolaydan zora rastgele bir form
  seçilir; uyarlamalı form `PLACEMENT_TEST_MODE=adaptive` ile açılabilir (o zaman bir bölüm bitince sonraki açılır,
  ADR 0010). Simülasyonda tam isabet %57,8, bir seviye içinde %98,6 (uyarlamalıda %62,5 ve %99,1). Soru gezgini, klavye
  kısayolları (`1–4`/`A–D` seç, `5` emin değilim, `Enter` ileri, `Backspace` veya `Shift+←` geri).
- **Sonuç:** seviye ve olasılıklar (sınırda durumu dahil), "İngilizce DNA'nız" alan çubukları, en sık 3 hata ve
  nedenleri, çalışma planı, PDF/Markdown, isteğe bağlı ve geri alınabilir paylaşım bağlantısı
  (`/verify/...`, kimlik doğrulaması yapılmadığını açıkça belirtir).
- **Hızlı tahmin tespiti:** `PLACEMENT_RAPID_GUESS_MODE=off|flag|exclude` (varsayılan `off`: puanlar değişmez).
- **Kimlik:** e-posta istenmez. Tarayıcı rastgele bir kimlik tutar; sunucuda yalnızca anahtarlı özeti (HMAC)
  saklanır. Google ile giriş isteğe bağlıdır (`GOOGLE_CLIENT_ID`) ve yalnızca başka cihazdan devam etmeyi
  sağlar; Google hesabının yalnızca kimliği (`sub`) kullanılır, e-posta/ad/fotoğraf saklanmaz. Kurulum adımları
  aşağıda "Google sign-in" bölümünde.
- **Gizlilik:** `/gizlilik` (TR) ve `/privacy` (EN) sayfalarında KVKK aydınlatma metni **taslağı** var; yayından
  önce hukuki kontrol ve yer tutucuların doldurulması gerekir.
- Mimari kararlar `docs/adr/`, psikometrik ve ürün kararları `DECISIONS.md` içinde.

## Architecture

```
 browser ──► web (Next.js, :3000) ──/api/*──► api (FastAPI, :8000, N replicas) ──► PostgreSQL / SQLite
              same-origin proxy                stateless: every request rebuilds   └─► Redis (rate limits)
              UI, i18n, timer, /verify         the test from the stored answers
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
removal of Streamlit and how its tests were migrated (0006), deployment and scaling (0007), Redis rate limiting and
signed share ids (0008), no email and optional Google sign-in (0009), free navigation with frozen routing (0010), the
linear form as the default (0011).
Psychometric judgement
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
| `PLACEMENT_SECRET_KEY` | – | 64+ hex characters; identity hashing and token signing. Same value on every replica |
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
| `PLACEMENT_TEST_MODE` | `linear` | Form of new tests: `linear` (all questions open from the start) or `adaptive` (multistage) |
| `PLACEMENT_ALLOW_FIXED_MODE` | `false` | Allows the fixed form, the same for everyone (`mode: "fixed"`; comparison only) |
| `PLACEMENT_REDIS_URL` | – | Shared rate-limit windows for all replicas; memory fallback if Redis is down |
| `PLACEMENT_RAPID_GUESS_MODE` | `off` | `flag` warns about rapid guessing, `exclude` also drops rapid answers from the score |
| `PLACEMENT_LISTENING_ENABLED` | `false` | Listening quota (20%); needs listening items with clips in the bank |
| `PLACEMENT_AUDIO_DIR` | `data/audio` | Listening clips (`audio_path` in the bank is relative to it) |
| `PLACEMENT_ITEM_BANK_DIR` | `data/item_bank` | Location of the JSON item bank |
| `PLACEMENT_GOOGLE_CLIENT_ID` (or `GOOGLE_CLIENT_ID`) | – | Optional Google sign-in: OAuth web client id; unset hides the button |
| `API_ORIGIN` (web) | `http://127.0.0.1:8000` | Where the web server proxies `/api/*` |
| `PUBLIC_BASE_URL` (web) | `http://localhost:3000` | Public address (https in production), for absolute share-preview URLs |

## Google sign-in (optional)

The test needs no account and asks for no email: the browser keeps a random id, and the API stores only a keyed
hash of it. Signing in with Google is optional and only adds one thing, continuing an unfinished test on another
device. Only Google's account id (`sub`) is used; the email, name and picture in the token are never read or stored
(ADR 0009). Without `GOOGLE_CLIENT_ID` the Google button does not appear.

Setting it up in the [Google Cloud Console](https://console.cloud.google.com/):

1. Create or pick a project.
2. **APIs & Services → OAuth consent screen** (Google Auth Platform → Branding / Audience):
   - User type **External**.
   - App name, support email and developer contact.
   - **App home page:** `https://<your-domain>/`; **privacy policy:** `https://<your-domain>/gizlilik` (English:
     `/privacy`); authorised domain: `<your-domain>`.
   - Scopes: none beyond the defaults (`openid`, `email`, `profile` are what Sign in with Google uses; the app reads
     only the account id).
   - Publishing status: press **Publish app** so it is **In production**. While it is *Testing*, only listed test
     users can sign in. With only the default scopes no Google verification review is needed.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type **Web application**.
   - **Authorised JavaScript origins:** `http://localhost:3000` (development) and `https://<your-domain>`
     (production; the same value as `PUBLIC_BASE_URL`). No redirect URIs are needed (popup mode).
4. Put the client id (`….apps.googleusercontent.com`; it is not a secret) in `.env` as `GOOGLE_CLIENT_ID` and
   restart: `docker compose up -d`. The API checks the format at startup and announces the id in `/api/meta`; the
   page loads Google's script only when the user clicks "Continue with Google".

The API fetches Google's signing keys from `https://www.googleapis.com/oauth2/v3/certs` (cached), so it needs
outbound HTTPS when Google sign-in is on. If Google cannot be reached, sign-in fails with
`identity-provider-unavailable` and starting without signing in still works.

## HTTP API

OpenAPI: `/api/openapi.json`, interactive docs: `/api/docs`. Errors are `application/problem+json` with a stable
`code` (for example `invalid-stage-transition`, `session-expired`, `concurrent-modification`).

| Method | Path | |
|---|---|---|
| POST | `/api/test/start` | `{"device_id"}` or `{"google_credential"}`: new test (201) or resume (200). 409 `resumable-session-exists` says how far an unfinished test got |
| GET | `/api/test/session/{id}` | State, served positions and the editable range; `ETag` |
| GET | `/api/test/question/{item_id}` | A served item: stem parts, passage, shuffled options with opaque ids |
| POST | `/api/test/answer` | Answer any served item in any order, or change any answer; idempotent; `If-Match` |
| POST | `/api/test/finish` | Close once every question is answered (`ready_to_finish`); `{"abandon": true}` stops early |
| GET | `/api/test/result/{id}` · `/pdf` · `/markdown` | Result and card (`?lang=tr|en`) |
| POST / GET | `/api/admin/login` · `/sessions` · `/exposure` · `/export/{sessions,responses}.csv` | Operator surface |
| GET | `/api/test/audio/{item_id}` | The recording of a served listening item (session token) |
| POST / DELETE | `/api/results/{id}/share` | Publish (needs `{"consent": true}`) or revoke a public link |
| GET | `/api/verify/{share_id}` | Public summary of a shared result (404 when forged, unknown or revoked) |
| GET | `/healthz` · `/readyz` · `/metrics` · `/api/meta` | Liveness, readiness, Prometheus, public config |

## How the test works

**Default form (`linear`, ADR 0011).** All 28 items are chosen when the test starts: the targets are spread evenly
over the A1–C2 anchors, easiest first, and each position takes one of the 5 units closest to its target at random
(seeded per session), with the same content quotas, passage handling and no-repeat rule as the adaptive form. Every
question can be opened, skipped and changed at any time until the test is finished; the score uses the final
answers. The price is precision: 57.8% exact and 98.6% within one level against 62.5% and 99.1% for the adaptive
form (simulation below).

**Adaptive form (`PLACEMENT_TEST_MODE=adaptive`).**
- **Routing stage:** 10 items aimed at 1 A1, 2 A2, 3 B1, 3 B2 and 1 C1 anchor.
- **Re-estimation:** theta is re-estimated by EAP after each stage. The targeted stage aims at `theta − 0.31`, where
  an item with c = 0.25 is most informative; the refinement stage aims halfway between theta and the nearest cut.
- **Content balance:** each position first picks the slot kind (type/domain) furthest behind its quota. When the
  preferred choice is impossible the engine relaxes in a fixed, logged order: band fallback → other kind →
  oldest-seen repeat.
- **Free navigation:** nothing is locked. A part (10 / 10 / 8 items) is served in full, so its questions can be
  answered in any order or skipped; when its last missing answer arrives it routes the test and the next part opens.
  Every answer stays editable until the test is finished. Routing is frozen at that moment (`routed_correct`), so
  later changes never change the items already chosen; the score uses the final answers (ADR 0010).
- **No repeats:** a user who retakes from the same browser (or Google account) gets new items for 5 attempts
  (144-item bank).

**Scoring.** The headline is the level with the highest posterior probability; a result is borderline when theta
is within 0.30 × SE of a cut score; sub-skill bands need at least 5 items; strengths and focus areas rank skill
tags by observed minus expected correct answers.

## Validation

These outputs come from the 144-item bank. The simulation figures describe **the algorithm under idealised
assumptions, not real-world validity**.

### Gate 1: item bank validation (`python tools/validate_bank.py`)

```
level      cloze   error_id    reading  lexical_p  listening  total
A1             7          6          5          6          0     24
A2             7          6          5          6          0     24
B1             7          5          8          4          0     24
B2             7          5          8          4          0     24
C1             7          7          5          5          0     24
C2             7          6          5          6          0     24
total  144 items, 14 passages
domains: grammar=56, reading=36, vocabulary=52
key is strictly longest option in 24% of items, shortest in 23%

OK: item bank passed all checks.
```

### Gate 2: tests

- **Python:** 287 tests (279 on SQLite; 8 more against PostgreSQL when `PLACEMENT_TEST_DATABASE_URL` is set),
  97% line coverage of `placement` and `placement_api`; `mypy --strict` reports no issues in 47 source files;
  `ruff check` and `ruff format --check` are clean. They cover the engine and scoring, the SQL repository
  (lifecycle, legacy database upgrade, racing writers, racing starts), the application services (answering a part in
  any order, frozen routing, editing closed parts, finishing, resume), the HTTP API (auth, no key leakage,
  idempotency, `If-Match`, concurrency, expiry, rate limiting, admin, metrics, JSON logs without identifiers, Google
  ID-token checks against a local RSA key), the CLI and the frontend contract.
- **Frontend:** 41 Vitest tests (formatter, navigator rules, jumping anywhere in the linear form, API client, drift-free timer, every keyboard shortcut,
  skipping and returning, opening the next part, editing an earlier part, the finish confirmation, the audio
  player's play limit, domain bars, borderline state, the start card with and without Google, the share flow and
  the verify reader's 404), `tsc` strict and type-aware ESLint.
- **End to end:** `tools/e2e_smoke.py` passed against `next start` + `placement-api` on SQLite and against
  `docker compose` on PostgreSQL and Redis, also with the API scaled to 3 replicas. It covers keyboard input, a
  375 px test screen, and share -> verify page -> OpenGraph image -> revoke -> 404. Screenshots:
  `docs/screenshots/web/`.
- **Rapid-guess study** (`python tools/simulate.py --n 2000 --seed 42 --rapid-guess-study`, simulated times):
  for examinees who rapid-guess 40% of items, `exclude` raises exact agreement from 24.1% to 51.7% and removes
  a -1.11 logit bias; engaged examinees are almost unaffected (60.5% -> 60.1%). See
  `docs/simulation_rapid_guess.txt`.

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

**Linear form** (`--mode linear`, the default for new tests; full output in `docs/simulation_linear.txt`):

```
                         ideal     misspecified
exact CEFR agreement     57.8%     55.1%
within one level         98.6%     97.5%
mean SE                  0.552     0.554
RMSE of theta            0.586     0.619
retakes (3 attempts)     0 repeated items
```

A 40-item run (`--length 40`, no code change) gives 66.4% exact and 99.6% within one level against a 65.7%
oracle ceiling (`docs/simulation_40.txt`). Length, not routing, limits accuracy: 28 items give an SE of about
0.47 even with perfect targeting.

### Gate 4: personas through the API (`python tools/run_personas.py --seed 42`)

Three simulated learners answer with the 3PL probability for their true ability, through the same HTTP requests
the frontend sends:

```
A2-like: true theta -1.5 -> headline B1 (28 answers)
B2-like: true theta +0.5 -> headline B1 (28 answers)
C1-like: true theta +1.5 -> headline C1 (28 answers)
```

The result cards are in [docs/run_through_en.md](docs/run_through_en.md) and
[docs/run_through_tr.md](docs/run_through_tr.md). They use the default linear form. Each persona is one random draw,
so a single miss says little, but it is in line with the lower precision above; with the adaptive form the same
seeds gave A2, B2 and C1, byte-for-byte identical to the old Streamlit app (ADR 0006).

## Deployment

**Vercel (site and API in one project, Neon Postgres, Upstash Redis; Turkish): [docs/DEPLOY_VERCEL.md](docs/DEPLOY_VERCEL.md).**

**Step-by-step for one server with your own domain (Turkish): [docs/DEPLOY.md](docs/DEPLOY.md)** — `docker-compose.prod.yml` adds Caddy (HTTPS from Let's Encrypt on 80/443, `www` and `http` redirects, HSTS), closes the web container's own port and refuses to start without real secrets.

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
  place. Old records were keyed by an email hash, which no new identity can match: their data stays (admin
  exports, calibration), but returning users start a fresh no-repeat history and old unfinished tests cannot be
  resumed (ADR 0009).
- **Public site:** set `PUBLIC_BASE_URL` to the https address, terminate TLS at the edge proxy (and send HSTS
  there), and fill in the privacy notice placeholders in `frontend/src/i18n/privacy.ts` after legal review.
  The app sets no cookies: the test token lives in `localStorage`, the admin token only in memory.

## Limitations

- **Provisional parameters.** Every difficulty is an expert estimate (CEFR anchor ± 0.3), and every item uses
  a = 1.0 and c = 0.25. Nothing has been calibrated against real responses (see `docs/EXTENSIONS.md` §d).
- **Simulation-only evidence** for accuracy; real examinees and testlet effects will lower agreement.
- **Precision.** 28 four-option items cannot reach 70% exact CEFR agreement even in theory (oracle 63.9%). The
  default linear form gives up adaptivity for free navigation: 57.8% exact, 98.6% within one level (ADR 0011).
- **Bank size.** New items for 5 attempts per user; from the 6th on, the oldest-seen items are reused (logged).
- **Identity.** Without Google sign-in a user is a browser: clearing site data or switching browsers starts a
  new user (new no-repeat history, no resume). Google sign-in links devices but is optional.
- **Privacy notice** is a draft with placeholders (controller, contact, hosting, retention) and needs legal
  review; there is no automatic deletion job yet for the retention period it will state.
- **Rate limits** are shared through Redis, but keyed on the client address: without an edge proxy that
  overwrites `X-Forwarded-For`, every request in the compose stack looks like the Docker gateway (ADR 0007/0008).
- **Rapid-guess thresholds** are provisional reading-time estimates; the default mode is `off`.
- **Listening:** the infrastructure is in place (off by default), but there are no real recordings or listening
  items; the two sample clips are synthetic tones for tests. Plays are counted per item, so the items of one audio
  passage each get two plays, and the server trusts the play count the client reports.
- **Free navigation and gaming (adaptive form only).** Because earlier parts stay editable, someone can answer part 1 badly to get easier
  items and then correct it. The score then rests on easy items and is less precise; this is not detected yet
  (ADR 0010).
- **Not measured:** speaking and writing.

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
