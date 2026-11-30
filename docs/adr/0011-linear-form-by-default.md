# 0011. Every question open from the start: a random linear form by default

- Status: Accepted
- Date: 2026-11-30
- Refines: ADR 0010 (free navigation)

## Context

After ADR 0010 a test-taker could move freely inside the open part and back into earlier parts, but not ahead into
a part that had not been chosen yet. The owner asked for more: "go to question 28 at any time, to question 2 at any
time, to any question". In an adaptive test the later items do not exist until earlier answers have been scored,
so this needs every item to be chosen before the first answer, which means a non-adaptive form.

Measured with the project simulation (`--n 2000 --seed 42`, ideal scenario), before building it:

| | adaptive | linear | fixed (same form for all) |
|---|---|---|---|
| exact CEFR agreement | 62.5% | 57.8% | 58.2% |
| within one level | 99.1% | 98.6% | 98.4% |
| RMSE of theta | 0.512 | 0.586 | 0.592 |

The extremes lose most: A1 and C2 exact agreement fall by roughly 10 points, because no item can be aimed at a
learner whose level is not yet known.

## Decision

- **New mode `linear`, the default for new tests** (`PLACEMENT_TEST_MODE=linear`). Targets are the fixed form's
  layout (equal share of each CEFR anchor, easiest first), but each position takes one of the 5 closest units at
  random, seeded per session, so forms differ between people and retakes avoid seen items exactly as in the
  adaptive form. Content quotas, passages kept together and the relaxation order are unchanged.
- **All 28 items are selected when the test starts** (`engine.fill_open`). The client shows every question as open;
  answers can be given in any order and changed until "Finish the test".
- **The adaptive form stays** (`PLACEMENT_TEST_MODE=adaptive`), with the ADR 0010 behaviour. Running sessions keep
  the form they started with (`sessions.mode`), so switching the setting never breaks a test in progress.
- The frozen-routing mechanism of ADR 0010 is reused unchanged: for a linear form the whole form is one block, and
  routing values never influence selection there.
- The `fixed` form (no randomness) remains a comparison tool behind `PLACEMENT_ALLOW_FIXED_MODE`.
- Texts that promised adaptivity (landing page, how it works, FAQ, the sub-skill note) were rewritten; the FAQ
  states the linear form's accuracy (about 58% exact, 98% within one level).

## Consequences

- Precision drops as in the table. Persona run-throughs with the default seeds now give B1, B1, C1 for A2-, B2- and
  C1-like learners (one draw each; the adaptive form gave A2, B2, C1).
- The Wainer-strategy risk of ADR 0010 does not apply to the linear form: answers never influence which items appear.
- Everything else is unchanged: scoring, cut scores, exposure control, no-repeat retakes (0 repeats in the
  3-attempt study), the result card.
