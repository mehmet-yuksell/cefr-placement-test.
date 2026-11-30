# Decisions

Judgement calls made without asking, each with a one-line reason. Newest last.

## Phase 0 (approved by the product owner)

- **Gate A:** keep 28 items; the gate is within-one-level ≥ 95%, and exact agreement is reported next to an oracle ceiling for the same length. Reason: 70% exact needs about 50 items with a = 1, c = 0.25.
- **Early stop** is "one level has posterior probability ≥ 0.90 after ≥ 20 items", default off. Reason: SE < 0.30 is unreachable in 28 items.
- **No-repeat guarantee** is tested on a synthetic bank big enough to allow it; on the real bank, repeats happen only through logged relaxation. Reason: 72 items cannot give a mid-level user 3 disjoint 28-item tests.
- **On-the-fly MST:** stages are assembled at test time; theta is re-estimated only at stage boundaries. Reason: pre-assembled modules plus no-repeat plus a small bank are incompatible.
- **Integer slot quotas** come from a single `TEST_LENGTH` (default 28) by largest-remainder apportionment; content balance wins over difficulty. Reason: the product owner asked for one length constant.
- **Domain sub-scores** use a per-domain EAP band; % correct is secondary. Reason: in an adaptive test % correct is not comparable between people.
- **Strengths/focus tags** are ranked by observed minus model-expected correct. Reason: raw % correct is confounded by adaptive difficulty.
- **Email identity** is HMAC-SHA256 with an install-local key. Reason: a random per-record salt would make returning users unfindable.
- **Result card headline** is the single most likely level; level probabilities and any borderline note sit beneath it. Reason: product owner's instruction.

## Phase 1

- The project has its own git repo, outside the Obsidian vault. It started in `Desktop\placement_test` and moved to `Desktop\english` at the product owner's request. Reason: keeps code out of personal notes.
- `requirements.txt` installs the package itself (`-e .`) next to Streamlit. Reason: `pip install -r requirements.txt` then `streamlit run app.py` works with no path hacks.
- Added an optional `instruction` field (per-type default when omitted). Reason: the negative-stem rule needs to see the instruction separately from sentence text that may legitimately contain "not".
- Error-identification items come in two styles: `[bracketed]` segments in the stem, or four whole-sentence rewrites. Reason: the brief allows both; brackets make "key = exact option text" safe.
- `skill_tested` is one tag from a controlled list of 20 (10 grammar, 6 vocabulary, 4 reading) in `config.SKILL_TAGS`. Reason: tags must recur to support strengths/focus areas; free text would not.
- Domain is fixed by type, except cloze (grammar or vocabulary). Reason: makes the 40/35/25 domain mix reachable through slot quotas.
- The validator rejects British/American-marked spellings (colour/color, centre/center, ...). Reason: rule 7 (neutral variety) is cheap to enforce for spelling.
- "Explains every distractor" is checked mechanically only for distractors of ≤ 4 words (they must be quoted). Reason: long rewrite options are paraphrased, not quoted.
- Option-length balance: per item, the key may not exceed the longest distractor (or undercut the shortest) by more than max(3 chars, 25%); bank-wide, the key may be strictly longest or shortest in at most 40% of items. Reason: catches the "longest answer" cue without forbidding natural variation.
- C2-ERR-001: the error segment was widened from "are" to "are expected". Reason: the validator flagged the key as conspicuously short, which is a test-wise cue.
- Audit rewrites: A2-RDG-002 "suggest" → "want"; B1-RDG-001 "unsure" → "worried". Reason: both words are above the item's level.

## Phase 2

- Information-peak offset: targets use b = theta - 0.31 (the 3PL information peak for c = 0.25). Reason: aiming b at theta itself wastes information.
- Stage 3 aims halfway between theta2 and the nearest cut score, not at the cut itself. Reason: the brief says "biased toward" the boundary, and halfway keeps items informative for the examinee's own ability as well.
- Relaxation order: in-band unseen → any-distance unseen (`band_fallback`) → other kinds beyond quota (`content_relaxed`) → seen units from the oldest attempt (`repeat`) → end the test (`bank_exhausted`). Reason: the no-repeat promise to users outranks content balance, which outranks difficulty fit.
- A reading passage must fit inside the current stage, and must leave a remaining reading quota of 0 or at least 2. Reason: siblings are served consecutively, and quotas must stay reachable with 2–3-question passages.
- Each random draw uses `Random(f"{seed}:{position}")`. Reason: reproducible from the seed alone, with no RNG state to persist.
- The fixed form ignores the seed and uses N = 1 (closest item). Reason: it exists for debugging and comparison, so every first-time taker should get the same form.
- Level probabilities: a grid point lying exactly on a cut gives half its mass to each side. Reason: otherwise the grid biases probabilities upwards.
- The headline (and the simulation's classification) is the most likely level, not the band of the EAP point. Reason: consistency with the result-card headline.
- Ties in most-likely level go to the lower level. Reason: a conservative placement.
- No result below 10 answers (`MIN_ITEMS_FOR_RESULT`). An abandoned session with at least 10 answers gets a partial result marked incomplete. Reason: EAP with very few answers mostly reflects the prior.
- Retake study: the simulation runs 200 examinees × 3 attempts and reports repeats. The oracle ceiling is simulated with items at each examinee's own information peak. Reason: puts exact agreement next to the best achievable at this length (gate A).
- Misspecification scenario: true b = stored b + U(-0.5, 0.5), true a ~ U(0.7, 1.4). Reason: shows robustness to provisional parameters being wrong.

## Phase 3

- The app keeps the engine state in `st.session_state` and writes every answer to SQLite immediately. Resuming an interrupted session is not supported; starting again marks the old session `abandoned`. Reason: simple and loss-free for the calibration log; resume was not required.
- The soft timer is the elapsed time shown on each question (it refreshes per question, not every second). Reason: a live clock needs custom JavaScript, and timing is display-only.
- Options are shuffled with `Random(f"{seed}:{item_id}")`. Reason: stable across reruns within a session; the key position is never stored.
- `[segment]` markers are rendered underlined and bold, and gaps as escaped underscores. Reason: Markdown would otherwise turn `___` into formatting.
- The result card is rebuilt in the current language on every render. Reason: the TR/EN switch works on the result screen too.
- `PLACEMENT_DB`, `PLACEMENT_KEY` and `PLACEMENT_SEED` environment overrides were added. Reason: tests and the scripted run-through need an isolated database and a reproducible seed; normal use needs none of them.

## Phase 4

- Bank expanded to exactly 72 items (12 per level), with 18 reading items in 8 passages; two new 3-question passages sit at B1 and B2. Reason: 3-question passages make the 7-item reading quota reachable (2 + 2 + 3), and B1/B2 hold most examinees. Quality over count, as instructed.
- Audit of the new items rewrote A2-CLZ-003 ('can' was arguably defensible) and B1-RDG-003 (key said 'members'). Reason: one defensible key.
- The action plan has 4–5 steps: practice for up to 3 focus tags (topped up with the next-weakest tags), a level-appropriate reading habit, and the time estimate. Reason: always tied to the user's own weakest data.
- Time estimate wording: "a widely used rough guide is about 200 hours of guided study per level", with no source link. Reason: commonly cited planning figure; the brief forbids fabricated links.
- Can-do statements are original paraphrases, 2–3 per level, in both languages. Reason: no quoting of Council of Europe text.
- Persona run-through: personas answer probabilistically at theta -1.5 / 0.5 / 1.5 through the real app (AppTest), with seed 42 fixed before running; variability across seeds 1–10 is reported too. Reason: a single scripted run is a sample, not evidence.

## UI redesign (after product-owner feedback "looks terrible"; reference: fielse.com/tr/level-test)

- Ideas borrowed from the reference page (no content, branding or code copied): a landing page with hero, CTA and facts; one question per screen; an "I'm not sure" option; restoring an unfinished test; a CEFR explainer; an FAQ; copying the result; a retake button.
- Stayed on Streamlit (brief constraint) and restyled it with CSS plus HTML fragments from a new pure module, `placement/web.py`. Reason: no frontend build step, and the HTML builders stay unit-testable.
- Answer options are lettered cards (A–D) built by styling `st.radio` with CSS against its react-aria DOM. Reason: one click selects, the existing tests keep working, and there are no rerun-flicker hacks.
- "I'm not sure" (`models.UNSURE`) is a fifth choice and is scored as incorrect. The FAQ says plainly that a guess can be lucky and this option keeps luck out. Reason: the reference offers it; it is not presented as score-maximising, which would be untrue under 3PL.
- No "Back" button. Reason: the test is adaptive, so earlier answers drive item selection (the FAQ explains this). The reference's Back/Next pattern would break routing.
- Resume: on start, an unfinished session for the same email offers "continue" or "start new". Continue rebuilds the engine by replaying the stored answers (`engine.replay`, deterministic from the seed). If the bank changed, the old session is abandoned with a notice. Reason: a browser refresh would otherwise lose the test.
- A live timer is a tiny JavaScript component (display only). This replaces the per-question elapsed caption.
- Result page: a level ring, the CEFR scale with a ±1 SE band, probability bars per level, sub-skill tiles, strength/focus chips, numbered plan steps, a copyable result line and a Markdown download. Reason: makes uncertainty visible instead of one label, which is the main improvement over the reference.
- Theme in `.streamlit/config.toml` (indigo primary, light base). The font stack uses system fonts only. Reason: the app must work offline, so no Google Fonts.
- Inline SVG icons were replaced by text glyphs. Reason: `st.html` sanitises SVG away.
- The FAQ quotes simulation figures (about 99% within one level, about 60% exact) rather than a vague "reliable". Reason: honesty requirement.

## Retakes and bank growth (product owner: "the same user must not see the same questions again")

- Measured through the real app: with 72 items, attempt 2 had 0 repeats, attempt 3 had 12 of 28, and attempt 4 had 28 of 28. The selection logic was already correct (seen items are excluded first); the bank was too small. Reason: no algorithm can avoid repeats when 3 x 28 > 72.
- The bank was doubled to 144 items (24 per level, 14 passages). Per-kind totals are sized for 5 full attempts against per-attempt quotas of 4/4/7/7/6. Reason: 5 attempts x 28 = 140, which is at most 144.
- Verified through the real app ("Ali", an A2-like user, same email, 5 attempts): 0 repeats on every attempt, 140 distinct items. Regression tests: `test_real_bank_gives_five_attempts_without_repeats` (engine, A2/B2/C1 users) and `test_same_email_second_full_attempt_gets_new_questions` (end-to-end through the app).
- Simulation on the 144-item bank (n = 2000, seed 42): exact 62.5% (was 60.4%), within one level 99.1%. Maximum item exposure fell from 100% to 61.6%, and no examinee saw a repeat in the 3-attempt study.
- From the 6th attempt on, repeats are possible again. They are logged, the oldest-seen items are reused first, and the card shows a notice. Reason: unavoidable with a finite bank.
- Identity is the normalised email: "Ali@Example.com " and "ali@example.com" are the same user, but a different email counts as a new user. Reason: no accounts, by design (brief section 2).
- The timer uses `st.iframe` instead of the deprecated `st.components.v1.html`. Reason: deprecation warning in Streamlit 1.66.

## Going back within a part (product owner request, supersedes "No Back button")

- Users may go back and change answers only inside the current part. Reason: inside a part, item selection depends on the part's targets, content quotas, exposure and the seed, never on correctness (`_select_unit` reads no answers). So changes there cannot change which items appear, and `engine.replay` still rebuilds the same sequence. Theta is re-estimated at a part boundary and drives the next part, so earlier parts lock.
- One helper, `engine.editable_range(state)`, defines what is editable; the engine, app, navigator and tests all use it. It returns an empty range when the test is finished or when early stop is on, because a changed answer could reverse a stopping decision already taken.
- `engine.change_answer` only flips `state.answers[position]`. It never selects items, crosses a boundary or re-estimates theta.
- `storage.update_response` updates the stored answer in place, adds the revisit time to `response_time_s` and counts `changes`. It does not count exposure again. A safe `ALTER TABLE` migration adds `changes` to older databases.
- Navigating (Back, a navigator box) never saves an unsaved selection; only «Next» saves. Reason: auto-saving on Back from the front question would submit it, which can end a part and lock it without the user confirming. This behaviour is covered by `test_unsaved_selection_is_lost_when_navigating_away`.
- Part-end confirmation is implemented by relabelling the same `next` button («Finish this part» / «Finish the test») and adding a «Review answers» button. Reason: the existing tests and the persona tool click `next` repeatedly, so they keep working unchanged, and the user still has to confirm explicitly.
- «Finish the test» (quit) while a part-end confirmation is pending first saves the confirmed choice. Reason: the user already chose it and pressed «Next»; dropping it would silently lose an answer.
- Navigator box states are current, answered (editable), next, locked and not reached yet. Each state differs in fill and border style and in text (tooltip `help`), and locked boxes also show a lock badge, so colour is never the only cue. A legend explains them. Boxes are 40 px squares in a wrapping horizontal container: 6 per row at 375 px, with no horizontal scroll (verified: `scrollWidth` 375).
- Back/Next stay side by side on phones (CSS on the `navbtns` container), as the request put Back on the left and Next on the right.
- Response time: `shown_at` resets whenever the displayed question changes, so time on an earlier visit to the front question is not added when it is finally answered. Revisit time on an edited answer is added to that answer.
- The persona tool and the 116 earlier tests pass unchanged. The persona tool now draws a second random answer at each part end (it clicks «Next» twice), so its seed-42 headlines changed; the README reports the new values.

## Phase 2 fixes

- `requirements.txt` now pins `streamlit>=1.66`. Reason: the code uses `st.iframe`, `width="stretch"` and `st.container(horizontal=True)`, which `>=1.40` would not guarantee.
- Option-length balance: the key was the strictly longest option in 32% of items (46/144) and the strictly shortest in 6% (8/144). Distractors were lengthened, never the key changed, in 27 items (mostly reading and register items, whose options are phrases), giving 24% longest and 23% shortest; the target was 22–27% for both. Keys, meanings, misconceptions and levels are unchanged. Each edited item's `version` went up by 1, and `docs/ITEM_AUDIT.md` notes the change. Reason: with four options an unbiased bank has the key longest about 25% of the time; 32% is a test-wise cue.
- `validate_bank.py` now prints a warning (not an error) when the key-longest share exceeds 30%; the hard error stays at 40%. Reason: the product owner asked for a warning-level check.
- Version changes do not break resuming. Replay matches items by id, and `item_version` is only recorded for calibration. This is covered by `test_resume_ignores_item_version_changes`, which rewrites stored versions before resuming.
- Simulations regenerated on the 144-item bank: 28 items gives 62.5% exact and 99.1% within one level (unchanged, as expected, because option wording does not enter the model); 40 items gives 66.4% exact and 99.6% within one level, against a 65.7% oracle ceiling.

## Phase 3: measurement quality (simulation first, n = 2000, seed 42, 28 items, 144-item bank)

**Borderline zone.** The factor is now a parameter of `scoring.borderline_with` (default `config.BORDERLINE_SE_FACTOR`). The headline level is the most likely level whatever the factor, so headline accuracy cannot change. The factor only decides how often the card adds "you are near the X/Y boundary". So accuracy was judged on the clear results and on coverage (true level = headline, or = the named neighbour when flagged):

| factor | flagged borderline | exact (headline) | exact among clear results | coverage |
|---|---|---|---|---|
| 0.50 (old) | 48.9% | 62.5% | 69.7% | 82.2% |
| 0.40 | 38.2% | 62.5% | 69.2% | 79.1% |
| 0.35 | 33.7% | 62.5% | 68.1% | 77.3% |
| **0.30 (chosen)** | **28.6%** | **62.5%** | **67.3%** | **75.3%** |
| 0.25 | 23.2% | 62.5% | 66.7% | 73.4% |

- Decision: 0.30. Reason: it is the only tested value inside the requested 25–30% band, and headline accuracy is unchanged. The price is that results shown as clear are exact 67.3% instead of 69.7% (−2.4 points), and coverage falls from 82.2% to 75.3%: fewer warnings means some near-boundary results are no longer flagged. 0.25 overshoots the band and costs more; 0.35 stays above it.

**Routing mix with a C2 anchor (not adopted).**

| routing (10 items) | exact | within one | A1 exact | C2 exact |
|---|---|---|---|---|
| 1 A1, 2 A2, 3 B1, 3 B2, 1 C1 (current) | 62.5% | 99.1% | 40.4% | 42.7% |
| 1 A1, 2 A2, 2 B1, 3 B2, 1 C1, 1 C2 | 62.6% | 99.1% | 42.6% | 38.8% |
| 1 A1, 2 A2, 2 B1, 2 B2, 2 C1, 1 C2 | 62.0% | 99.0% | 41.5% | 38.8% |
| 2 A1, 2 A2, 2 B1, 2 B2, 1 C1, 1 C2 | 61.8% | 99.0% | 40.4% | 40.8% |

- Decision: keep the current routing. Reason: no variant improves C2 (all are lower), the A1 gains are within sampling noise (about 94 true-A1 and 103 true-C2 examinees, so ±5 points), and overall exact agreement does not improve. The extremes are limited by the N(0, 1) prior shrinking extreme estimates and by test length, not by where routing starts. The targeted and refinement stages already move to the extremes after 10 items.

**"I'm not sure".** It is still scored as wrong. A short note now appears under the options on every question ("«Emin değilim» yanlış sayılır; tahmin etmek şans eseri doğru çıkabilir." / "“I'm not sure” counts as wrong; a guess might be right by luck."), and the existing FAQ entry already says the same. Reason: users should know the consequence before choosing it.

## Phase 4: reliability and security

- SQLite now runs with `journal_mode=WAL` and `busy_timeout=5000 ms`. One module-level `threading.RLock` wraps every storage function (`@_locked`) and the connection setup, so the shared app connection never runs two statements or transactions at once. Reason: Streamlit serves each user session from its own thread, and the app shares one cached connection (`check_same_thread=False`). WAL and the busy timeout also let other connections (tools, a second process) wait instead of failing with "database is locked". A per-session connection was not used. Reason: the lock is simpler, and a cached connection is released cleanly on cache clear.
- Tests: 8 threads × 50 answers, through one shared connection and through 8 separate connections. No errors, 400 rows, exposure total 400. The database reports `journal_mode = wal`.
- Resume token: starting a test creates a random token (`secrets.token_urlsafe(18)`). The token is kept in the browser URL as `?resume=...`, and only its SHA-256 hash goes in `sessions.resume_token_hash` (safe `ALTER TABLE` migration). «Continue» is offered only when the URL token matches, compared in constant time. Otherwise the user sees a short explanation and only «Start a new test». `resume_test` re-checks the token. Reason: the email is not verified, so knowing someone's email must not reveal or continue their test. A query parameter was chosen over a cookie because it needs no JavaScript or extra component, survives a page reload, and is testable with AppTest.
- Reload tests now pass the token to the new AppTest session (`query_params["resume"]`), which is what a real browser reload does: the URL is kept. This models the same browser and does not loosen the test. A new test checks that another browser, or a forged token, cannot resume.
- Known limits, not solved here: anyone holding the resume URL can continue the test; and starting a new test with someone else's email still ends their unfinished test (they lose nothing already scored, but must restart). Real email verification needs an SMTP service; per the brief this is a separate decision for the product owner.

## Phase 5: additions

- PDF result card via `fpdf2` (pure Python), with DejaVu Sans regular and bold embedded from `src/placement/fonts`. The fonts were taken from the matplotlib wheel, with `LICENSE_DEJAVU`; the license allows redistribution. Tests extract the text with `pypdf` (dev dependency) and check ğ ş ı İ ö ü ç plus the whole Turkish alphabet. The PDF has the same sections as the Markdown card, and the Markdown download stays. Reason: core PDF fonts cannot encode Turkish letters.
- Admin screen: it exists only when `PLACEMENT_ADMIN_PASSWORD` is set and the URL has `?admin=1`. The password is compared in constant time. It shows a session table with a 10-character hash prefix, an exposure table and two CSV exports. The exports include the full keyed hash, which is pseudonymous and needed to link a user's attempts for calibration, but never an email, because none is stored. Reason: the product owner's spec, and a calibration export is the next real need (EXTENSIONS §d).
- Table headers on the admin screen are localised; CSV headers are fixed English field names. Reason: CSV is a data interface for scripts and must not change with the UI language.
- License: MIT (product owner's choice), copyright "Mehmet Yüksel". The name was inferred from the owner's site domain; correct it in `LICENSE` if needed.
- Dockerfile: `python:3.12-slim`; `PLACEMENT_DB` and `PLACEMENT_KEY` point to the `/app/data/runtime` volume. Reason: mounting a volume on `/app/data` would hide the item bank that ships in the image.
- Fixed form is hidden unless `PLACEMENT_ALLOW_FIXED=1`. Tests that need it set the variable; the persona tool never used it.
- CI: GitHub Actions on Python 3.11 and 3.12 runs `pip install -r requirements-dev.txt`, `ruff check .`, `python tools/validate_bank.py` and `pytest`. It was not run on GitHub here (no push, per instructions).
- The Dockerfile has not been built yet. `docker build` failed because the Docker Desktop engine was not running on this machine, and starting it was left to the owner. It still needs one `docker build` / `docker run` check.

## Architecture refactor: FastAPI + Next.js (2026-11-05)

The architectural decisions are ADRs in `docs/adr/` (0001-0007). Judgement calls that touch behaviour:

- The psychometric core (engine, scoring, bank rules, cut scores, borderline factor) is unchanged; only type
  annotations were added so `mypy --strict` passes. Reason: the brief forbids changing it, and the simulation and
  persona outputs are byte-identical before and after (ADR 0006).
- A selection the user has not yet sent is now kept when they navigate away and back. The Streamlit version
  dropped it. Reason: losing input on navigation is a usability defect, and nothing is stored until «Next», so
  scoring cannot change.
- The part-end confirmation is enforced by the server (409 `stage-confirmation-required`). Reason: a part's answers
  lock afterwards, so the rule must not depend on a well-behaved client.
- Idle tests close after 2 hours as `timeout`, a new status. Reason: tokens and resumable state must not live
  forever; a timed-out test still counts for exposure, and a partial result is shown from 10 answers, as with
  `abandoned`.
- Option ids are opaque, session-bound hashes, not indexes. Reason: indexes into the stored option order would
  reveal the key of items whose key is listed first in the bank.
- The resume token moved from the URL (`?resume=`) to a signed, expiring JWT kept in `localStorage`, stored on the
  server as a hash of its id and rotated on every resume. Reason: URLs leak through history, logs and sharing; the
  rotation revokes stolen copies.

## Plan: UX & measurement (2026-11-30, branch `feature/ux-and-measurement`)

**Green gate** for every phase: `pytest`, `mypy --strict src`, `ruff check .`, `ruff format --check .`,
`python tools/validate_bank.py`; plus `npm run typecheck|lint|test|build` when the frontend changes, and
`export_frontend_contract.py` + `npm run gen:api` with `test_frontend_contract.py` green when the API schema changes.
Every phase ends with a "Phase N" section here.

**Baseline (Phase 0).** Before any change: 189 passed, 1 failed (stale `messages.json`), 8 skipped (PostgreSQL;
run in Phase 8 against the compose database), pytest 22 s; mypy clean (40 files); ruff check clean; `ruff format
--check` would reformat 54 files at the default 88 columns; bank valid; frontend 18 tests, typecheck, lint and build
green (~40 s plus build).

**Phase 0 fixes.** `footer_credit` moved from the generated `messages.json` into `placement/i18n.py` (text identical,
code point for code point). `[tool.ruff] line-length = 120`, one value for lint and format (no other ruff, black or
isort settings existed); `ruff format` applied once in a formatting-only commit (all 27 ASTs unchanged, 407 lint rules
unchanged, `simulate.py --n 2000 --seed 42` output identical), listed in `.git-blame-ignore-revs`; CI runs
`ruff format --check .`.

**Phases.**
1. *Redis rate limiting.* A `RateLimiter` protocol; the in-memory sliding window stays; a Redis implementation
   (sorted set + Lua, atomic) is used when `PLACEMENT_REDIS_URL` is set. On any Redis failure: fall back to memory,
   warn once, never a 500. Compose gets `redis:7-alpine` (health-checked, not published). Not cached: sessions and the
   item bank (ADR 0001 stateless replay, ADR 0002 optimistic locking; the bank is already in process memory).
   ADR 0007's X-Forwarded-For caveat still applies: a shared limiter is only as good as the client address it keys on.
2. *Rapid-guess detection.* `PLACEMENT_RAPID_GUESS_MODE=off|flag|exclude`, default `off` (scores byte-identical).
   Per-type thresholds in `config.py`. The time of the *first* view is stored in a new `first_response_time_s` column
   (migration, never updated on changes), because `response_time_s` accumulates revisits. `exclude` drops fast answers
   from the *final* EAP whether right or wrong; routing between stages is left as it is, so item selection and replay
   stay independent of timing. `flag` only adds a flag and a warning. Simulations for the three modes go to `docs/`.
3. *Listening infrastructure* behind `PLACEMENT_LISTENING_ENABLED` (default off: slot shares, engine and simulation
   unchanged). `listening`/`LST` type and domain, `audio_path` on items and passages, validation of file existence and
   duration, a server-side replay limit of 2, audio served from `data/audio/` with path-traversal protection. Only
   1-2 synthetic, licence-free sample clips; no TTS, no real content.
4. *Result API.* Top-3 error cards from `TagScore.residual` (respecting `TAG_MIN_ITEMS`) with the
   `distractor_rationale` of the distractors actually chosen; fewer than 3 when data is thin. Revocable shares:
   an opaque `share_id` = random id + HMAC tag (key derived from `PLACEMENT_SECRET_KEY`), stored in a new `shares`
   table; `GET /api/verify/{share_id}` returns only level, scaled score, domain bands, date and test version, with an
   explicit "estimate, not a certificate, identity not verified" statement.
5. *Design system.* Inter and JetBrains Mono bundled through `@fontsource` (no CDN). Tailwind 4 tokens for colour,
   type scale, spacing, radius and shadow; light first, dark ready. CSS-only motion with `prefers-reduced-motion`.
   No behaviour change; screenshots refreshed.
6. *Test screen.* Keys `1-4`/`A-D`, `5` unsure, `Enter` next (opens the part-end dialog at a part end, never skips
   it), `Backspace`/`Shift+←` back; hints shown; all disabled while a dialog is open. Compact navigator without
   overflow at 375 px. Audio player with at most 2 plays, no seeking or speed change, replay count sent to the server.
7. *"English DNA" result screen.* Horizontal domain bars (no radar), probability distribution with the borderline
   state, top-3 error cards, rapid-guess warning, share dialog (copy link, LinkedIn, revoke), `/verify/[shareId]` and an
   `next/og` image with local fonts and the "estimated result" notice.
8. *Final verification.* Full gate, `docker compose up --build` with Redis, `e2e_smoke.py`, the 8 PostgreSQL tests
   against the compose database, README (TR/EN), ADR 0008, final report.

**Stop rules.** Changing the default behaviour of 3PL/EAP, the cut scores or the `409 stage-confirmation-required`
lock, or needing an external network service, paid API or new outside service, stops the work for a question.

## Phase 1: Redis rate limiting

- `RateLimiter` protocol in `placement_api/ratelimit.py` with two implementations: the existing in-memory
  `SlidingWindowLimiter` and `RedisSlidingWindowLimiter`, chosen when `PLACEMENT_REDIS_URL` is set. Redis keeps one
  sorted set per key; a Lua script prunes, counts and adds in one atomic step, so replicas cannot both take the last
  slot. Time comes from the Redis server (`TIME`), so replicas with skewed clocks share one time line; tests inject a
  clock. Keys expire with the window (`PEXPIRE`). Verified against `fakeredis` and against a real Redis 7 container
  (three limiter instances, one shared window).
- Failure handling: any `RedisError` falls back to the in-memory limiter for 30 s, then Redis is tried again. One
  WARNING per outage (`rate_limit_redis_unavailable`) and one INFO on recovery. Client retries are disabled
  (`Retry(NoBackoff(), 0)`, 0.25 s timeouts): redis-py's default backoff made a single failed call take 7.2 s,
  which would have stalled requests during an outage. `/readyz` reports the limiter backend for information only;
  a Redis outage never makes the API unready or returns 500.
- Compose: `redis:7-alpine`, health-checked, not published, no persistence, 64 MB with `volatile-ttl` eviction
  (the data is disposable windows). The API waits for it to be healthy.
- *Not cached in Redis:* sessions and the item bank. Caching sessions would reintroduce shared mutable state that
  ADR 0001 (stateless replay from the database) and ADR 0002 (optimistic locking on the row version) are designed
  to avoid, and the bank is already loaded once per process. Alternative rejected: a write-through session cache,
  for that reason and because replay costs about 3 ms.
- ADR 0007's caveat still holds: the limiter keys on the client address, which is trustworthy only behind an edge
  proxy that overwrites `X-Forwarded-For`. A shared limiter removes the `replicas x limit` multiplication, not that.

## Phase 2: rapid-guess detection (effort moderation)

- `PLACEMENT_RAPID_GUESS_MODE=off|flag|exclude`, default `off`. In `off` the score is computed by the unchanged
  `score_responses` on every answer (tests assert equality with the plain engine score); the default simulation
  output is byte-identical.
- **What counts as rapid.** An answer faster than its item type's threshold on the item's *first* view:
  cloze 2.0 s, lexical/pragmatic 2.5 s, error identification 3.0 s, reading 4.0 s (`config.RAPID_GUESS_THRESHOLDS_S`).
  Reason: a fixed 3 s is too strict for a one-gap cloze and too lenient for a reading question, whose stem and four
  options take longer to read. The values are the shortest plausible reading time of a typical item of each type
  (roughly 10-15 words at fast silent reading speed, the idea behind normative-threshold methods such as NT10);
  they are provisional. The response export now includes `first_response_time_s` so they can be set from real data
  (for example 10% of each item's median time) once there is some. Alternative not chosen: per-item thresholds
  from word counts, because word count says little about decision time without data to calibrate it.
- **First-view time.** `response_time_s` accumulates every revisit, so it can hide a rapid first guess. Migration
  0003 adds `responses.first_response_time_s`, written with the answer and never updated. Existing rows are
  back-filled only where `changes = 0` (the two times are then equal); changed answers stay NULL = unknown, which
  is never treated as rapid.
- **`exclude` drops rapid answers whether right or wrong.** Dropping only fast correct answers would remove lucky
  guesses but keep unlucky ones, pulling theta down (a test shows it). Fewer than 10 remaining answers give no result.
- **Only the final score is moderated; routing between stages is not.** Making stage targets depend on response
  times would couple item selection to timing, so `engine.replay` would need the times to reproduce a test and the
  locked-part rule would rest on them. The simulation shows the final-score moderation alone recovers most of the
  accuracy.
- **Warning.** With a rapid-guess share above 20% (`RAPID_GUESS_WARN_SHARE`), modes `flag` and `exclude` add the
  `low_effort` session flag, a notice on the result card (screen, Markdown, PDF) and, in `exclude`, a sentence saying
  how many answers were left out. The API returns an `effort` summary with every result.
- **Simulation** (`docs/simulation_rapid_guess.txt`, n = 2000, seed 42; simulated times, 20% of examinees
  rapid-guess 40% of items):

  | group | mode | exact | within one | RMSE | bias | warned |
  |---|---|---|---|---|---|---|
  | engaged | off / flag | 60.5% | 99.3% | 0.527 | -0.003 | 0.0% |
  | engaged | exclude | 60.1% | 99.2% | 0.530 | -0.002 | 0.0% |
  | disengaged | off / flag | 24.1% | 70.1% | 1.417 | -1.112 | 0.0% / 98.8% |
  | disengaged | exclude | 51.7% | 96.3% | 0.665 | -0.000 | 98.8% |

  `exclude` removes the large negative bias for disengaged takers at almost no cost for engaged ones. The default
  stays `off` because the thresholds are not yet calibrated and changing default scoring needs the owner's decision.

## Phase 3: listening infrastructure (behind `PLACEMENT_LISTENING_ENABLED`, default off)

- **Schema** (docs/EXTENSIONS.md §a): item type `listening` (`LST`), domain `listening`, tags Gist / Detail /
  Speaker attitude (TR/EN names and study advice). A listening item has its own `audio_path` or belongs to an audio
  passage (a passage with `audio_path`; its text is an optional transcript). Paths are relative to `data/audio/`.
- **Validation** (`validate_bank.py` / `load_bank`): the path must be relative, forward-slash, inside the audio
  directory, with an allowed extension (.wav, .mp3, .ogg); the file must exist; the length must be 1-120 s. WAV
  lengths are measured with the standard library (`wave`); other formats must declare `audio_duration_s`, because
  measuring them would need a new dependency (ffprobe or mutagen). Only listening items may carry audio; reading
  items need text passages. Empty transcripts are not reported as duplicate passage texts.
- **Off means unchanged.** Quotas come from `slot_quotas(length, listening)`; with `False` the dict is identical to
  before, and the engine never selects a unit whose kind has no quota, so a bank that *contains* listening items
  behaves exactly like one without (tested seed by seed). Default simulation output is byte-identical. The listening
  sub-score appears only when a session has listening items, so existing result cards are unchanged.
- **On:** listening takes 20% of the test (6 of 28) and the other kinds keep their proportions. Starting the API with
  listening on and no listening item in the bank stops it at startup with a clear `ConfigurationError`.
- **Replay safety.** `sessions.listening` (migration 0004) records the quota a session started with; replay uses it,
  so turning the setting on or off never breaks a test in progress.
- **Play limit enforced by the server.** Answers carry `play_count`; above `MAX_AUDIO_PLAYS` (2), or any plays for
  an item without audio, the API answers 422 `play-limit-exceeded`. The count is stored in `responses.play_count`.
  Known limit: the server trusts the reported count (it cannot observe playback); a modified client could report
  fewer plays. Counting audio downloads instead was rejected because browsers re-request ranges while playing.
- **Serving.** `GET /api/test/audio/{item_id}` (session token required, only items already served, `private,
  no-store`). The path comes from the validated bank, never from the request, and is resolved and checked against
  the audio directory again before reading (a test forces a `../` entry and gets 404). The image copies `data/audio`.
- **Migration note:** 0004 uses plain `ADD COLUMN`. In batch mode, SQLite rebuilt `sessions` and the rebuild failed
  on the `responses` foreign key as soon as rows existed; a copy of the real local database (57 answers) upgrades.
- **Samples:** `data/audio/samples/tone-a.wav` (2 s) and `tone-b.wav` (3 s), sine tones written by
  `tools/make_sample_audio.py`, public domain, no speech. No TTS, no downloaded audio, no listening items in the
  shipped bank; tests use a synthetic bank (`tests/listening_bank.py`).

## Phase 4: result API (error analysis and sharing)

- **Top-3 errors** (`report.top_error_cards`, `errors` in `GET /api/test/result/{id}`): the skill tags with the most
  negative `TagScore.residual` (observed minus model-expected correct answers per item), only tags backed by at least
  `TAG_MIN_ITEMS` (2) items: the same rule as the card's focus areas, so the two always agree. Raw wrong counts were
  rejected: they mostly measure how hard the adaptive test made the items, not a weakness. Each card lists the wrong
  answers in that tag with the `distractor_rationale` of the option actually chosen ("I'm not sure" has none) and the
  tag's study advice. Fewer than three cards when fewer tags qualify.
- **Shares.** `POST /api/results/{session_id}/share` with `{"consent": true}` (409 `not-shareable` without consent or
  without a completed, scored test; partial results of abandoned tests are not shareable), `DELETE` revokes. One active
  share per result; sharing again returns it. The public id is 16 random bytes + a 12-byte HMAC-SHA256 tag (key derived
  from `PLACEMENT_SECRET_KEY` for the purpose "shares"), base64url, 38 characters: the session id never appears in a
  URL, ids cannot be guessed, and forged, truncated or foreign ids are rejected by the signature check before any
  database lookup (a test asserts zero lookups). Revocation is a `revoked_at` column (migration 0005); revoked and
  unknown ids give the same 404 `share-not-found`.
- `GET /api/verify/{share_id}` returns exactly: level, level group, scaled score, domain bands (level or null),
  completion date, test version (`<package version>+bank.<8-char hash of item ids and versions>`) and the notice
  "Estimated, CEFR-aligned result — not an official certificate; identity has not been verified" (TR/EN). No user
  hash, answers, IP or session id. Responses are `no-store` so a revoked share stops working at once (a 60-second
  public cache was considered and rejected for that reason).
- Alternative rejected: a signed, self-contained token carrying the result (no table). It could not be revoked
  without a blocklist, and it would put the result in the URL.

## Phase 5: design system

- **Fonts** bundled with the app: `@fontsource-variable/inter` and `@fontsource-variable/jetbrains-mono` (5.3.0,
  pinned). Next.js copies the woff2 files into its own static assets (13 files, only the needed Unicode ranges are
  fetched); a browser check confirms `Inter Variable` loads and the page makes no external request. Google Fonts and
  CDNs stay out (offline operation, CSP `font-src 'self'`). Variable fonts were chosen over static weights: one file
  per subset covers every weight the UI uses.
- **Tokens** in `globals.css` (`@theme`): semantic colours (ink, ink-2, muted, subtle, line, surfaces, track,
  brand, ok, warn, danger, info), a type scale (caption to display), radii (chip, control, tile, panel, card, hero),
  elevation (card, raised, hero, pop) and motion (durations, easing, `enter` and `pop` keyframes). Components no longer
  contain raw colour values; a script replaced every `bg-white`, `slate-*`, `red-*`, `sky-*` and hex literal with a
  token, and a grep shows none left.
- **Contrast** was measured, not assumed. Three pairs failed WCAG AA: muted text on the page background (4.45:1),
  green strength chips (3.58:1) and muted text on the brand tint (4.26:1). Muted is now `#5f6b7d` (>= 4.83:1 on every
  light surface), `ok` is `#047857` (5.21:1). Disabled controls use `subtle` (3.0:1; WCAG exempts disabled controls,
  but they stay legible). Focus is a solid 2 px brand outline with a 2 px offset (6.3:1 on white) instead of a
  45%-transparent ring.
- **Dark theme** values exist under `[data-theme="dark"]` but nothing sets that attribute yet, so behaviour and
  appearance stay light-only. Following `prefers-color-scheme` automatically was rejected for now: the result
  hero, level colours and charts still need a dark review.
- **Motion:** CSS only (cards and toasts enter with a 220 ms fade-up, dialogs scale in); no Framer Motion.
  `prefers-reduced-motion` collapses every animation and transition.
- Behaviour is unchanged: the 18 frontend tests and the e2e smoke test pass as before; screenshots refreshed. (A
  first screenshot run hit the Docker stack still serving the old build on port 3000; those images were discarded and
  the run repeated against the new build on port 3100.)

## Phase 6: test screen (keyboard, navigator, audio player)

- **Shortcuts** (`lib/shortcuts.ts`, a pure function, plus a listener component): `1`-`4` or `A`-`D` choose, `5`
  "I'm not sure", `Enter` next, `Backspace` or `Shift+←` back. Plain arrows stay with the Radix radio group, which
  moves between options with them. `Enter` uses the normal "next" path, so at a part end it opens the confirmation
  dialog and never skips it. Nothing fires in text fields, with Ctrl/Alt/Meta, or for `Enter` on a focused button or
  link (its own activation would run twice; a radio option is the exception because it ignores `Enter`). All
  shortcuts are off while a dialog is open or a request is in flight. A hint with `<kbd>` keys is shown from the `sm`
  breakpoint up; on touch screens it would be noise.
- **Navigator**: unchanged states and rules (current, answered/editable, next, locked with a lock icon and disabled,
  upcoming disabled); boxes are 36 px on phones and 40 px from `sm`, so 28 boxes wrap into four rows at 375 px. The
  e2e test now starts a test at 375 px and asserts there is no horizontal overflow.
- **Audio player** (listening items only): no native controls, so there is no seek bar or speed menu; a rate change
  from elsewhere is reset to 1. A play counts when it starts, a second play cannot start while one is running, the
  plays left are announced, and the count goes to the server with the answer, which refuses more than 2 (Phase 3).
  The clip is fetched with the session token and played from a blob URL (an `<audio src>` cannot send a bearer
  token). Known limit: plays are counted per item; the items of one audio passage each get their own two plays.
- **Found and fixed:** the question API sent an audio passage's text (its transcript) like a reading passage, which
  would have let a listener read the answer. Audio passages now return only their title; a test asserts it.
- **Strings:** the new interface strings live in `frontend/src/i18n/ui.ts` (TR/EN, merged with the generated
  catalogue, same placeholder syntax; a test checks both languages have the same keys and placeholders), per the brief.
  This refines ADR 0005: backend-produced text stays in `placement/i18n.py`.

## Phase 7: "English DNA" result screen and share card

- **Domain bars**, not a radar: with three axes a radar's area exaggerates differences and the shape depends on axis
  order. Each domain is a horizontal bar on the A1-C2 scale (position from the domain's EAP theta, computed by the API
  as `position_pct`) with its level and correct count. A suppressed domain shows "not enough questions" and no bar, so
  the screen never draws a guess.
- **Level probabilities** keep all six levels; when the result is borderline a badge names both levels ("Borderline:
  B1 / B2") and the neighbouring level's row is highlighted next to the headline level.
- **Top-3 error cards** from Phase 4 data, each wrong answer with the chosen option, the key and why the chosen
  distractor is wrong (item content marked `lang="en"`). **Rapid-guess warning** as a banner under the headline when
  the API reports `low_effort`; the same notice is then not repeated in the action plan.
- **Sharing:** a dialog lists exactly what the link reveals, states that it is an estimate and not a certificate, and
  needs a consent checkbox before "Create link". The link can be copied, opened, posted to LinkedIn (the standard
  share-offsite URL, opened by the user; no LinkedIn script or SDK is loaded) or revoked.
- **`/verify/[shareId]`** is a server component: it validates the id format, asks the API, and answers with the
  site's 404 for forged, unknown or revoked ids. The page shows the notice first, then level, score, date, test
  version and domain bands; `?lang=en` switches language. **OpenGraph image** with `next/og`: level, group, score,
  domain bands and "Estimated result · not an official certificate". Fonts are the static Inter WOFF files (Satori
  cannot read WOFF2), copied with their OFL licence into `frontend/assets/og-fonts` and traced into the standalone
  build; latin and latin-ext are registered under separate family names so bold Turkish letters (ş, ğ) get the bold
  face (the first render used the regular face for them). The image uses literal colours because Satori does not
  resolve CSS variables.
- **Found while verifying:** the same-origin proxy only forwarded GET and POST, so revoking a share from the browser
  never reached the API; it now forwards DELETE too, and the e2e test revokes a share and expects 404 from the public
  page. `metadataBase` comes from `PUBLIC_ORIGIN` (compose default `http://localhost:3000`), without which preview
  images would point at localhost. The share panel got its own heading; it had duplicated "Share your result".

## Phase 8: final verification

- `docker compose up --build` brings up db, redis, migrate (to `0005_shares`), api and web, all health-gated;
  `/readyz` reports `rate_limiter: redis`, and the e2e run writes its windows to Redis. `tools/e2e_smoke.py` passes
  against the stack.
- The 8 PostgreSQL repository tests, skipped since the start of this work, were run against the compose PostgreSQL
  (a separate `placement_test` database, port published only for the run and removed afterwards). They first failed:
  the test helper `reset_postgres` listed tables by hand and did not drop the `shares` table added in Phase 4. It now
  drops whatever the schema metadata defines. With `PLACEMENT_TEST_DATABASE_URL` set, all 266 tests pass.
  (The brief named `PLACEMENT_DATABASE_URL`; the tests read `PLACEMENT_TEST_DATABASE_URL` so a test run can never
  point at the application's own database, whose tables the reset drops.)
- README updated (Turkish summary, configuration, endpoints, test counts, limitations) and ADR 0008 added.

## Web release: no email, optional Google sign-in, privacy notice

Assumption: this work followed items 6 and 7 of the request; items 1-5 were not part of the message. They were read
from 6 and 7 as "remove the email, add an optional Google sign-in" and implemented as below (ADR 0009).

- **Email removed.** The start card asks for nothing. The browser creates a 128-bit random id once
  (`placement.device` in `localStorage`) and sends it as `device_id`; the API stores HMAC-SHA256 of
  `"device:<id>"`. Reason: the email was never verified or used for contact, only hashed; a random id does the same
  job without collecting personal data. Retakes from the same browser still avoid seen items, and resuming still
  needs the session's resume token.
- **Google optional** (`GOOGLE_CLIENT_ID`, announced through `/api/meta`). The user hash is HMAC of `"google:<sub>"`.
  Reason for optional: the test works without an account, and a required login would exclude people and make
  Google a hard dependency. What it adds: resuming on another device (an authenticated identity may resume without
  the resume token; the token rotates, so the other device's copy is revoked). Email, name and picture claims are
  never read or stored; neither is the token.
- **Verification** with PyJWT (`pyjwt[crypto]`, RS256 only) against Google's JWKS, cached for an hour; audience,
  issuer, expiry and a non-empty ASCII `sub` are required. Tests use a locally generated RSA key through the same
  key-source interface, so no test touches the network.
- **GIS loaded on click only.** Reason: a visitor who never signs in sends nothing to Google. Cost: one extra click
  (our button, then Google's official button).
- **Offline rule lifted.** The site is published on the web, so "runs entirely locally / no external service" was
  removed from the texts. Fonts stay self-hosted (speed and privacy). The CSP allows only
  `https://accounts.google.com/gsi/` beyond the site itself. `Referrer-Policy` moved from `no-referrer` to
  `strict-origin-when-cross-origin` because GIS checks the requesting origin; other sites still get only the origin.
- **Texts.** Every TR/EN string that mentioned the email was rewritten (start card, `cta_note`, `feat5`, `feat6`,
  FAQ, resume notices, `admin_privacy`, the share dialog). New keys: `google_*`, `invalid_identity`,
  `privacy_link`. Problem codes: `invalid-identity` (422), `invalid-credential` (401),
  `identity-provider-unavailable` (503); `invalid-email` is gone.
- **Privacy notice** at `/gizlilik` and `/privacy` (text in `frontend/src/i18n/privacy.ts`), linked from every
  footer. It is a draft: the page sources start with a comment saying so, and the controller, contact, hosting,
  retention period and legal grounds are placeholders for legal review. Every factual statement in it was checked
  against the code (what is stored, IP addresses only in the 60-second rate-limit window and never in logs, no
  cookies).
- **Cookies.** The application sets none (test token in `localStorage`, admin token in memory), so there is nothing
  to mark Secure/SameSite; a test asserts that no API response sets a cookie. TLS and HSTS belong to the edge proxy.
- **Configuration.** `PUBLIC_ORIGIN` renamed to `PUBLIC_BASE_URL`; `GOOGLE_CLIENT_ID` added to `.env.example` and
  compose (the API reads `PLACEMENT_GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_ID`, and refuses a value that is not an
  `….apps.googleusercontent.com` client id). README has the Google Cloud Console steps.
- **Existing data.** Old records keep their email-based hashes. No new identity can match them, so returning users
  start a fresh no-repeat history and old unfinished tests cannot be resumed; the answers stay for calibration.

## Free navigation: no locked parts (ADR 0010)

The request: "kilitleri kaldır, kilitli bölüm olmasın, birisi istediği soruya istediği zaman geçebilsin". Asked
before building, the owner chose "adaptive, unlocked" over a fixed linear form and over "backwards only".

- **A whole part is served when it opens** (`engine.fill_stage`). Reason: selection inside a part never depends on
  answers, so this shows exactly the items the one-by-one flow would have shown. Evidence: the default simulation
  (`--n 2000 --seed 42`) and both persona run-throughs (`docs/run_through_{tr,en}.md`) are byte-for-byte unchanged.
- **The next part opens when every question of the current one is answered**, without a confirmation. Reason: later
  parts do not exist before the ability is re-estimated; asking "are you sure?" made sense only while the part then
  locked.
- **Routing is frozen per part** in `responses.routed_correct` (migration 0006, set in the same transaction as the
  closing answer). Reason: the session is rebuilt from its answers on every request; replaying with changed answers
  would choose different later items and make the session unrecoverable. Existing rows are backfilled with
  `is_correct`, which is exact because their parts were locked.
- **The score uses the final answers.** Reason: EAP is valid whatever route the items came by; the user's last choice
  is the answer.
- **Finishing is an explicit step** once everything is answered (`ready_to_finish`, "Testi bitir" with a confirmation
  that answers cannot change afterwards). Reason: answering the last question must not end the test while every
  answer is meant to stay editable. "Testi bitir" in the header finishes normally when everything is answered and
  abandons otherwise.
- **"Next" without a choice skips** the question; after the last question of the open part the screen returns to the
  first unanswered one, and when a part opens it jumps to that part's first question.
- **Removed:** `confirm_stage_end`, `editable_from`/`editable_to`, the `stage-confirmation-required` problem, the
  engine's `editable_range`, `change_answer`, `stage_start` and ordered `replay` (replaced by `replay_stages`), and
  the texts about locking. The navigator states are now current / answered / open / upcoming.
- **Considered and not done:** a fully answered test that times out is still recorded as `timeout` (the idle sweep
  is one bulk SQL update that does not score). The front end prompts to finish as soon as everything is answered.
- **Known risk:** deliberately failing a part to get easier items and then correcting it (the Wainer strategy) is
  possible and not flagged. A possible follow-up is a flag when many routed answers change after their part closed.

## Every question open from the start (ADR 0011)

The request: "hepsi için kiliti kaldır, istediği zaman 28'e, istediği zaman 2'ye ya da herhangi bir soruya
gelebilsin". The earlier option list had already said that this needs a non-adaptive form and costs accuracy; the
cost was measured again before building (adaptive 62.5% exact / 99.1% within one; linear 57.8% / 98.6%).

- **A random linear form, not the existing fixed form.** Reason: the fixed form gives every first-time taker the same
  28 items, which spreads the answers to the whole bank around and makes exposure lopsided. The linear form keeps the
  fixed form's target layout but draws among the 5 nearest units per position with the session seed, exactly like the
  adaptive form, so every test is different and retakes still avoid seen items. Accuracy is the same as the fixed
  form's (57.8% vs 58.2%, within noise).
- **Easiest first.** Reason: a short warm-up of A1 items helps nervous learners, and anyone may jump ahead anyway.
- **Adaptive kept as a setting** (`PLACEMENT_TEST_MODE`), because it is more precise and the work of ADR 0010 is
  still valid there. The default simulation (`tools/simulate.py` with no `--mode`) still runs the adaptive form, so
  its output stays comparable across versions; the linear figures are in `docs/simulation_linear.txt`.
- **The part labels (Warm-up, Adapt, Fine-tune) and the part-wise progress bar are hidden for a linear form**;
  one progress bar is shown. The note about parts opening appears only in the adaptive form.
- **Routing freeze generalised:** the repository's `routes_from` marks every answer from the start of the closed
  block, which is one part in adaptive mode and the whole form in linear mode (it used to select by stage number).
- **Persona run-throughs regenerated** with the linear form (B1, B1, C1 for A2-, B2- and C1-like learners).

## Going live on one server

- **Caddy as the edge proxy** (`deploy/Caddyfile`, `docker-compose.prod.yml`). Reason: it obtains and renews Let's
  Encrypt certificates by itself, and without `trusted_proxies` it replaces any client-sent `X-Forwarded-For` with
  the real address, which is exactly what ADR 0007 asks of the edge for the rate limiter (`PLACEMENT_PROXY_HOPS=1`
  stays correct because the web proxy forwards the header unchanged). Verified locally with `DOMAIN=localhost`:
  HTTPS 200, `http` and `www` redirect, HSTS and CSP present, port 3000 closed, and a forged
  `X-Forwarded-For: 6.6.6.6` ignored by the limiter.
- **The production overlay requires real secrets** (`${VAR:?}`) and forces `PLACEMENT_ENVIRONMENT=production`.
  Reason: the base compose file falls back to a published development key and database password, which the
  production check in the API cannot detect because a key *is* set.
- **The web container's port is not published in production** (`ports: !reset []`): a direct port would let
  clients bypass Caddy and forge `X-Forwarded-For`.
- HSTS without `includeSubDomains`, so other subdomains of the owner's domain are not forced onto HTTPS.

## Vercel: site and API in one project

The owner chose "everything on Vercel" over "site on Vercel, API on a server".

- **Vercel Services** (`vercel.json`, beta, available on every plan): `web` is the Next.js app in `frontend/`,
  `api` is the FastAPI app, and top-level rewrites send `/api/*` to the API with the path unchanged. Reason: one
  domain and one public edge. With two separate projects the site's proxy would call the API across Vercel's edge,
  which overwrites `X-Forwarded-For` with the caller's address, so every visitor would share one rate-limit bucket.
  In one deployment the browser's request reaches the API directly, and `PLACEMENT_PROXY_HOPS=1` reads the address
  Vercel sets. Not yet checked on a live deployment; check Redis keys after the first deploy.
- **`vercel_app.py` at the repository root** puts `src` first on the import path before creating the app. Reason:
  Vercel's docs do not say whether a src-layout project is installed as a package, and importing from the checkout
  also keeps the data paths (item bank) pointing at the deployed files. The in-process idle sweep is off there
  (a frozen function cannot run it); idle sessions still close when they are next touched.
- **`DATABASE_URL`, `REDIS_URL` and `KV_URL` are accepted** as fallbacks for the `PLACEMENT_*` names, and
  `postgres://` URLs are rewritten to `postgresql+psycopg://`. Reason: the Neon and Upstash integrations inject
  those names, so connecting a store needs no copying of secrets.
- **Migrations are run by hand** with the unpooled Neon URL (`placement-api migrate`), not at cold start or in the
  build. Reason: concurrent cold starts would race on the DDL, and a build step would migrate production from
  preview builds too.
- **Server-side calls from the site** (the `/verify` page and its OpenGraph image) default to the production domain
  (`VERCEL_PROJECT_PRODUCTION_URL`) when `API_ORIGIN` is not set; `PUBLIC_BASE_URL` falls back the same way.
- `.vercelignore` keeps the local database, key file, `.venv`, `node_modules` and build output out of CLI uploads.
