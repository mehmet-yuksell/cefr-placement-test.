# 0010. Free navigation: no locked parts, routing frozen when a part ends

- Status: Accepted; since ADR 0011 it applies to the adaptive form, which is no longer the default
- Date: 2026-11-30
- Supersedes: the navigation rules of ADR 0003 (stage confirmation, locked parts) and ADR 0005 (locked boxes)
- Refines: ADR 0001 (stateless replay)

## Context

The test is a three-part multistage adaptive test (10 / 10 / 8). Until now a test-taker could change answers only
inside the current part; ending a part needed a confirmation (409 `stage-confirmation-required`) and then locked its
answers, because the next part is chosen from the ability estimated at that boundary. Users asked to move freely:
any question, any time, no locked parts.

Two facts make this possible without giving up adaptivity:

1. Selection inside a part depends only on the part's targets, the content quotas, the seed and the items already
   selected, never on answers. A whole part can therefore be selected the moment it opens, and it is exactly the set
   the one-by-one flow would have shown (checked: the default simulation and both persona run-throughs are
   byte-for-byte unchanged).
2. EAP scoring does not depend on the order or the route by which items were given. Scoring the final answers is
   valid whatever answers routed the test.

What cannot be free is the future: a later part does not exist until the earlier one has routed the test.

## Decision

- **A part opens in full.** All its questions are served at once and may be answered in any order or skipped.
- **A part routes the test when its last missing answer arrives.** Theta is estimated from that part's answers and
  the next part opens. No confirmation is asked and nothing is locked.
- **Every answer stays editable** until the test is finished, in any part.
- **Routing is frozen.** When a part routes the test, each of its answers stores the correctness it had then
  (`responses.routed_correct`, migration 0006, written in the same transaction as the closing answer). The stateless
  replay (`engine.replay_stages`) uses those values, so changing an old answer never changes which items later parts
  showed and a session always rebuilds. Existing rows were backfilled with `is_correct`: their parts were locked,
  so that was the routing value.
- **The score uses the current answers**, not the routing ones.
- **Finishing is explicit.** When every question is answered (`ready_to_finish`) the client offers "Finish the test";
  `POST /api/test/finish` with `abandon: false` is refused until then. Stopping early with `abandon: true` is
  unchanged. A fully answered test that is never finished times out like any other.
- **API:** `confirm_stage_end`, `editable_from`/`editable_to` and the `stage-confirmation-required` problem are
  removed; `SessionOut` gains `ready_to_finish`, `positions` lists the whole open part, `current_position` is the first
  unanswered question.
- The optional early stop (a simulation option, off by default) is not used by the service: it would decide in the
  middle of a part from answers that may still change.

## Options considered

- *Fixed linear form* (all 28 questions known from the start): truly free, but loses adaptivity and exact agreement.
- *Unlock only backwards* (sequential serving, past answers editable): keeps one-by-one serving but does not allow
  skipping, which users asked for.
- *Re-route after every change* (re-select later parts when an old answer changes): items already answered would
  vanish or change under the user; rejected.

## Consequences

- A test-taker can deliberately answer a part badly to get easier items next and then correct the first part
  (the "Wainer strategy"). The final EAP then rests on easy items and on a corrected routing part; the estimate is
  less precise, and with few hard items it can be biased. This is the known cost of review in adaptive tests. It is
  not detected or flagged yet.
- The next part opens only when the current one is complete, so a skipped question must be answered before the next
  part is reachable.
- Exposure counts and the no-repeat history still count answered items only; a question that was shown in an open
  part but never answered is not counted as seen.
