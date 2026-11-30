# 0003. HTTP API contract, problem details and session tokens

- Status: Accepted; the stage confirmation and locked parts are superseded by ADR 0010
- Date: 2026-11-05

## Context

The test moves from a Streamlit page to an API consumed by a separate frontend. The API is public, so it must
not leak answer keys, must be safe to retry over flaky mobile networks, and must give clients errors they can
act on. Resuming must stay limited to the browser that started a test (the guarantee the Streamlit app gave
with its URL token).

## Decision

**Endpoints** (OpenAPI at `/api/openapi.json`, docs at `/api/docs`):

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/test/start` | New test (201) or resume (200, `resume: true` + `resume_token`). 409 `resumable-session-exists` when an unfinished test exists and neither `resume` nor `force_new` is set; its body says `answered`, `length`, `can_resume`. |
| GET | `/api/test/session/{id}` | State, served positions, `editable_from`/`editable_to`, `ETag`. |
| GET | `/api/test/question/{item_id}` | Stem parts, passage, shuffled options with session-bound ids, the user's own stored choice. Only for items already served in this session (403 otherwise). |
| POST | `/api/test/answer` | Answer the current item or change one in the current part. Optional `If-Match`. |
| POST | `/api/test/finish` | Close (`abandon: true` stops early). Idempotent. |
| GET | `/api/test/result/{id}` (`/pdf`, `/markdown`) | Result and localised card (`?lang=tr|en`), recomputed from the answers. |
| POST/GET | `/api/admin/login`, `/sessions`, `/exposure`, `/export/*.csv` | Operator surface; 404 unless `PLACEMENT_ADMIN_PASSWORD` is set. |
| GET | `/healthz`, `/readyz`, `/metrics`, `/api/meta` | Operations and public configuration. |

**Rules enforced by the server, not just the UI.**
- An answer that ends a part needs `confirm_stage_end: true`; otherwise 409 `stage-confirmation-required` with
  the part's range. A buggy client cannot lock a part by accident.
- Only positions in the current part are editable; others give 409 `invalid-stage-transition`.
- Requests are idempotent: repeating an answer that is already stored returns 200 and writes nothing.
- Concurrency uses the version from ADR 0002. `ETag: W/"<version>"` is returned and `If-Match` is honoured (412).
- Option ids are `sha256(seed:item:text)[:12]`, so neither ids nor order reveal the key, and an id from one session
  means nothing in another. No response contains `correct_answer`, an explanation or difficulty parameters for an
  item whose result is not yet available.

**Errors** are RFC 7807 `application/problem+json` with a stable `code` (also the suffix of
`type = urn:placement:problem:<code>`), `instance` and `request_id`. Validation errors never echo input values,
because they may contain an email address. Unexpected exceptions become an opaque 500.

**Tokens.** HS256 JWTs (`sub` = session id, `aud`, `iss`, `jti`, `iat`, `nbf`, `exp`; default lifetime 24 h),
signed with a key derived from the master secret by HMAC (`placement.security.derive_key`). The session row stores
only `sha256(jti)`, compared in constant time, so:
- resuming issues a new token and silently revokes the old one;
- a leaked database row cannot be replayed as a token;
- a valid token for another session is rejected.
Sessions additionally expire after 2 h of inactivity (410 `session-expired`, status `timeout`); a periodic sweep
and the lazy check on access both close them. Admin tokens use a separate audience and a 60-minute lifetime.

**Abuse limits.** `POST /api/test/start` and `POST /api/admin/login` are rate-limited per client IP
(30/min by default) inside each process; bodies over 64 KiB get 413. A global limit belongs in the gateway.

## Options considered

- *Opaque random session tokens looked up in the database.* Equally revocable, but every request would need a
  token lookup before anything else, and expiry would live only in the database.
- *Cookies instead of bearer tokens.* Would need CSRF protection for the POST endpoints. The frontend keeps the
  token in `sessionStorage` and sends it explicitly.
- *Option indexes instead of ids.* Indexes into the stored option order would reveal the key position of items
  whose key is always listed first in the bank.

## Consequences

- Any HTTP client can drive the test, not only the bundled frontend, and every rule above is tested in
  `tests/test_api.py`.
- Multi-instance deployments must share `PLACEMENT_SECRET_KEY`. Startup refuses to run in production without it,
  because per-host key files would make replicas hash emails differently and reject each other's tokens.
