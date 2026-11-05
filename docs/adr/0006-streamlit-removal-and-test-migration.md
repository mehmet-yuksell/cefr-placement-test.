# 0006. Remove Streamlit; migrate its tests to the service, API and frontend layers

- Status: Accepted
- Date: 2026-11-05
- Supersedes: the Streamlit UI (`app.py`, `placement.web`), the `sqlite3` storage module (`placement.storage`)
  and the Streamlit admin helpers (`placement.admin`)

## Context

With the API (ADR 0003) and the frontend (ADR 0005) in place, the Streamlit code paths duplicate behaviour and
would drift. The brief requires the existing tests to stay green, but 4 of the 15 test modules exercised Streamlit
itself (`AppTest`, HTML fragments, the shared-connection lock). Deleting the code means those exact tests cannot
run any more, so each guarantee they gave has to move to the layer that now owns it, and equivalence has to be shown.

## Decision

Delete `app.py`, `src/placement/web.py`, `src/placement/storage.py`, `src/placement/admin.py`, `.streamlit/` and
the Streamlit dependency. Every guarantee of the retired tests moved before the deletion:

| Retired test | Guarantee | Now covered by |
|---|---|---|
| `test_app.py` (22 tests) | invalid email, full test persisted, quit early → no result → retake with new items, partial result after 10, language switch, "unsure" scored wrong, resume after reload, fresh start abandons the old test, second attempt without repeats, back and change, unsaved selection, future boxes not clickable, part-end confirmation and review, last-question confirmation, changed answers survive reload, result uses changed answers, resume despite item version bumps, other browser cannot resume, admin closed without password, admin password, exports without email, fixed form hidden | `tests/test_services.py`, `tests/test_api.py`, `frontend/src/components/test/TestRunner.test.tsx`, `tools/e2e_smoke.py`. The "unsaved selection is lost" behaviour was deliberately changed: drafts are now kept (ADR 0005) |
| `test_storage.py` (8) | email normalisation and keyed hash, session lifecycle, no plaintext email in the database, change in place without re-counting exposure, legacy columns migrated, parallel writes lose nothing, token stored only as a hash | `tests/test_sql_repository.py` (also on PostgreSQL), `tests/test_security_and_presentation.py` |
| `test_web.py` (4) | stem escaping and segment/gap marking, question and result fragments | `stem_parts` tests (server) and `Stem`/`ResultView` rendered in the component and e2e tests; React escapes text by construction |
| `test_admin.py` (1) | exposure table sorting and the no-session case | `test_admin_exposure_sorts_and_handles_no_sessions`, `test_admin_login_listing_exposure_and_exports_contain_no_email` |

`tools/run_personas.py` now drives the HTTP API instead of `AppTest`.

## Evidence of equivalence

1. `tools/simulate.py --n 2000 --seed 42` output is byte-for-byte identical before and after (engine untouched).
2. The old Streamlit persona tool (from `master`) and the new API persona tool produce **byte-identical result
   cards** for all three personas in both languages with seed 42. One artefact of the old tool had to be
   neutralised for the comparison: at a part end, its first «Next» only opened the confirmation, and the loop drew
   a fresh random answer for the same item on the second pass. With that redraw suppressed, the outputs match. The
   committed `docs/run_through_*.md` are regenerated with the new tool, so their headlines (A2/B2/C1) differ from
   the previously committed ones (A1/B1/C1), which carried that artefact.
3. The baseline migration upgrades a Streamlit-era SQLite file in place (`test_streamlit_era_database_is_upgraded_in_place`),
   and the old key-file format is read unchanged (`test_existing_streamlit_key_file_is_compatible`), so returning
   users keep their no-repeat history.

## Consequences

- One UI and one persistence implementation remain.
- `master` still holds the Streamlit version; this branch replaces it.
