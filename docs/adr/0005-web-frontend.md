# 0005. Next.js frontend behind a same-origin proxy, with a generated contract

- Status: Accepted; the locked navigator boxes are superseded by ADR 0010
- Date: 2026-11-05

## Context

Streamlit re-runs the whole script on every interaction, renders HTML through a sanitiser (no SVG, no real
components) and cannot be deployed or scaled separately from the logic. The test screen needs a responsive
question navigator, accessible option cards, modal confirmations and a timer that does not drift.

## Decision

- **Next.js 16 (App Router) + React 19 + TypeScript (strict, `noUncheckedIndexedAccess`) + Tailwind CSS 4**,
  Radix UI primitives (radio group, dialog, accordion) for accessible behaviour, lucide icons.
  `output: "standalone"` gives a small Node server image.
- **Same-origin proxy.** `src/app/api/[...path]/route.ts` forwards `/api/*` to `API_ORIGIN` (runtime
  configuration). The browser never talks to the API host directly, so no CORS, the API needs no public
  exposure, and the CSP can be `connect-src 'self'`. Only an allow-list of headers crosses the proxy, and an
  unreachable API becomes a 502 problem.
- **One source of truth per contract.**
  - UI strings stay in `placement/i18n.py`. `tools/export_frontend_contract.py` writes `messages.json`
    (strings, level names, FAQ) and `test-config.json`. The frontend formats the Python placeholders
    (`{n}`, `{pct:.0f}`, `{minutes:02d}`) with `pyFormat`, and a unit test checks every placeholder in the
    catalogue uses a supported spec.
  - API types come from the FastAPI OpenAPI document (`frontend/openapi.json` → `npm run gen:api` →
    `src/lib/api-schema.ts`).
  - `tests/test_frontend_contract.py` fails when any generated file is stale.
- **State.** The server is authoritative (ADR 0001); the client holds only the session it fetched, a cache of
  served questions and *draft selections*. A selection is kept per item until it is sent, so going back and
  forth no longer loses an unsaved choice (the Streamlit version lost it). The client asks before an answer that
  ends a part, and the server enforces the same rule (ADR 0003). On 409 the client reloads the session and tells
  the user; on 410/401 it explains and offers the home page.
- **Timer.** `useElapsed` derives the value from `performance.now()` relative to an anchor (the server's
  `time_spent_s` at load) instead of counting ticks. Ticks align to whole seconds and the value is recomputed
  when the tab becomes visible, so throttled or sleeping tabs cannot drift.
- **Credentials.** The session token lives in `localStorage`, so the browser that started a test can resume it
  after closing the tab, which is the guarantee the prototype gave. Admin tokens stay in memory only.
- **Accessibility.** Navigator boxes have accessible names ("Question 3: locked, its part has ended"),
  `aria-current`, a lock icon and distinct borders, so colour is never the only signal. Dialogs trap focus.
  Item content is marked `lang="en"` inside the Turkish UI, which fixes casing (`MY FRIEND MARIA`, not
  `MY FRİEND MARİA`) and screen-reader pronunciation. Motion is reduced under `prefers-reduced-motion`.

## Consequences

- Two deployables (API, web) that scale independently; the web tier is stateless.
- Changing a string or an API model needs `python tools/export_frontend_contract.py` and `npm run gen:api`.
  CI fails otherwise.
- Verification layers: Vitest unit and component tests (`npm test`), `tsc` and ESLint (type-aware rules), and
  `tools/e2e_smoke.py`, a Playwright walk through the real stack (landing, start, part confirmation and review,
  locking, back and change, reload, finish, PDF, a 375 px layout).
