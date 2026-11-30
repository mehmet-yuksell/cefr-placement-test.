# 0009. No email; optional Google sign-in; the "offline, no external services" rule is lifted for the web release

- Status: Accepted
- Date: 2026-11-30
- Supersedes: the email identity of DECISIONS.md (MVP) and the offline rule of the UX & measurement plan
- Refines: ADR 0003 (API contract), ADR 0005 (web frontend)

## Context

The test asked every user for an email. The email was never verified and never used to contact anyone: it was only
hashed into a user id, so that a retake avoids seen items and an unfinished test can be found again. Asking for it
still costs trust and conversion, makes the site look like a mailing-list form, and is personal data under KVKK that
the service did not need. The application is now going to be published on the web, so the earlier rule "runs fully
offline, no CDN, no external script or service" no longer describes the product.

## Decision

**Identity without email.**
- `POST /api/test/start` takes `device_id` (a random 128-bit id the browser creates once and keeps in
  `localStorage`) or `google_credential`. The `email` field is removed; sending it is a validation error.
- The stored `user_hash` is HMAC-SHA256 over `"<kind>:<subject>"` with the installation key, so a browser id and a
  Google account id can never map to the same user. No migration: the column and its meaning (a keyed hash) are
  unchanged.
- A browser id is a bearer of nothing secret: resuming still needs the session's resume token, as before.

**Google is optional.**
- It is off unless `GOOGLE_CLIENT_ID` is set; the API publishes the client id in `/api/meta` and the start card shows
  "Continue with Google" only then. The plain start button stays the main path.
- The only thing it adds is continuing an unfinished test on another device: a verified Google identity may resume
  without the resume token (the token is rotated, so the first device's copy is revoked). Retake variety then also
  follows the account across devices.
- The ID token is verified in the API with PyJWT against Google's published keys (RS256 only; audience = client id;
  issuer `accounts.google.com`; expiry, with 30 s leeway). Only `sub` is used. The email, name and picture claims are
  never read, logged or stored, and the token itself is not stored. Unreachable key endpoint → 503
  `identity-provider-unavailable`; a bad token → 401 `invalid-credential`; Google not configured → 404.
- Google's script is loaded only after the user clicks the button, so a visitor who does not sign in sends no
  request to Google. The CSP allows exactly `https://accounts.google.com/gsi/` (script, style, frame, connect).

Why optional rather than required: the test is useful without an account, a required login would exclude people
without a Google account or unwilling to link one, and it would make Google a hard dependency of the core flow.

**The offline rule is lifted.** The application is deployed as a public website; Google sign-in is the one external
service it may contact, and only on request. What stays: fonts are self-hosted (speed, privacy, no font CDN), there
are no analytics or ad scripts, and no other third-party origin is allowed by the CSP.

**Release hygiene.** A draft KVKK privacy notice at `/gizlilik` and `/privacy`, linked from every footer; its
placeholders and legal grounds need legal review. `PUBLIC_BASE_URL` (renamed from `PUBLIC_ORIGIN`) and
`GOOGLE_CLIENT_ID` are in `.env.example`. `Referrer-Policy` is `strict-origin-when-cross-origin` instead of
`no-referrer`, because GIS checks the requesting origin; other sites still receive only the origin, never a
`/verify/...` path.

## Options considered

- *Keep the email, make it optional*: still a personal-data field with no use beyond hashing; a random id does the
  same job without collecting anything.
- *Magic-link email login*: needs SMTP, a mail provider and deliverability work, for a feature (cross-device resume)
  that Google covers optionally.
- *Load GIS on every landing page view* (one click less): every visitor would contact Google; rejected for privacy.
- *Session cookie (HttpOnly, Secure, SameSite) instead of `localStorage`*: the app sets no cookies today (tokens in
  `localStorage` and, for the admin, in memory), so there is no cookie to harden; moving the test token into a cookie
  would change the resume and proxy design and is left as a possible follow-up. A test asserts that no API response
  sets a cookie.

## Consequences

- No email, name or photo is collected anywhere; the admin views and exports already showed only hash prefixes.
- Existing records keep their old email-based hashes, which no new identity reproduces: their data remains for
  admin exports and calibration, but returning users start a fresh no-repeat history and old unfinished tests
  cannot be resumed.
- Without Google, clearing site data or switching browsers makes a new user. This is the intended trade-off.
- With Google on, the API needs outbound HTTPS to `www.googleapis.com` (keys are cached for an hour).
