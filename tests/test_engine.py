import json
from collections import Counter

import pytest

from placement import engine
from placement.config import ANCHOR_B, slot_quotas
from tests.conftest import make_bank


def run(bank, answer, **kwargs):
    """Run a whole test; ``answer(item)`` returns True for a correct answer."""
    state = engine.new_test(bank, **kwargs)
    while (item := engine.current_item(state, bank)) is not None:
        engine.record_answer(state, bank, item.id, answer(item))
    return state


def knows_up_to(theta):
    return lambda item: item.difficulty_b <= theta


def test_full_adaptive_test_meets_quotas_and_keeps_passages_together(big_bank):
    state = run(big_bank, knows_up_to(0.0), seed=1)
    assert len(state.answers) == 28 and state.finished
    kinds = Counter(engine.kind_of(big_bank.get(i)) for i in state.selected)
    assert kinds == {f"{t}/{d}": n for (t, d), n in slot_quotas().items()}
    assert state.flags == []
    assert [e["position"] for e in state.events if e["event"] == "stage_end"] == [10, 20]
    for pid in {big_bank.get(i).passage_id for i in state.selected} - {None}:
        positions = [n for n, i in enumerate(state.selected) if big_bank.get(i).passage_id == pid]
        assert positions == list(range(positions[0], positions[0] + len(positions)))
        assert len(positions) == len(big_bank.passage_items(pid))
        assert engine.stage_of(state, positions[0]) == engine.stage_of(state, positions[-1])
    json.dumps(state.to_dict())


def test_routing_stage_follows_level_plan(big_bank):
    state = engine.new_test(big_bank, seed=3)
    assert state.targets[:10] == [ANCHOR_B[x] for x in ["A1", "A2", "A2", "B1", "B1", "B1", "B2", "B2", "B2", "C1"]]
    assert all(t is None for t in state.targets[10:])


def test_stronger_examinee_gets_harder_items(big_bank):
    strong = run(big_bank, knows_up_to(2.0), seed=5)
    weak = run(big_bank, knows_up_to(-2.0), seed=5)

    def mean_b(state):
        later = state.selected[10:]
        return sum(big_bank.get(i).difficulty_b for i in later) / len(later)

    assert mean_b(strong) > mean_b(weak) + 2.0


def test_same_seed_same_test_different_seed_differs(big_bank):
    a = run(big_bank, knows_up_to(0.5), seed=11)
    b = run(big_bank, knows_up_to(0.5), seed=11)
    c = run(big_bank, knows_up_to(0.5), seed=12)
    assert a.selected == b.selected and a.events == b.events
    assert a.selected != c.selected


def test_fixed_form_is_identical_across_seeds_and_spans_all_levels(big_bank):
    a = run(big_bank, knows_up_to(0.0), seed=1, mode="fixed")
    b = run(big_bank, knows_up_to(2.0), seed=99, mode="fixed")
    assert a.selected == b.selected
    assert {big_bank.get(i).cefr_level for i in a.selected} == set(ANCHOR_B)
    assert not [e for e in a.events if e["event"] == "stage_end"]


def test_no_repeats_across_three_attempts(big_bank):
    seen: dict[str, int] = {}
    attempts = []
    for attempt in (1, 2, 3):
        state = run(big_bank, knows_up_to(0.3), seed=100 + attempt, seen=seen)
        assert "repeat" not in state.flags
        attempts.append(set(state.selected))
        seen.update(dict.fromkeys(state.selected, attempt))
    assert not attempts[0] & attempts[1]
    assert not attempts[0] & attempts[2]
    assert not attempts[1] & attempts[2]


def test_real_bank_repeats_only_through_logged_relaxation(real_bank):
    seen: dict[str, int] = {}
    repeats_seen = False
    for attempt in range(1, 8):  # 7 x 28 > 144, so later attempts must reuse items
        state = run(real_bank, knows_up_to(0.5), seed=attempt, seen=seen)
        repeated = {i for i in state.selected if i in seen}
        logged = set()
        for event in state.events:
            if event["event"] == "repeat":
                unit = event["unit"]
                logged |= {i.id for i in real_bank.passage_items(unit)} or {unit}
        assert repeated <= logged
        if repeated:
            repeats_seen = True
            # Reuse starts with the user's oldest attempt.
            assert min(seen[i] for i in repeated) == min(seen.values())
        seen.update(dict.fromkeys(state.selected, attempt))
    assert repeats_seen
    assert len(state.answers) == 28


def test_band_fallback_is_logged():
    bank = make_bank(levels=("A1", "A2"))
    state = run(bank, lambda item: True, seed=2)
    assert "band_fallback" in state.flags
    assert len(state.answers) == 28


def test_content_relaxed_when_a_kind_is_missing():
    bank = make_bank(lexical=0)
    state = run(bank, knows_up_to(0.0), seed=4)
    assert "content_relaxed" in state.flags
    assert len(state.answers) == 28


def test_bank_exhausted_ends_the_test():
    bank = make_bank(cloze_grammar=1, cloze_vocab=0, error_id=0, lexical=0, passage_sizes=(), levels=("B1",))
    state = run(bank, knows_up_to(0.0), seed=1)
    assert state.finished and len(state.answers) == 1
    assert "bank_exhausted" in state.flags
    assert engine.current_item(state, bank) is None


def test_early_stop_when_enabled(big_bank):
    state = run(big_bank, lambda item: False, seed=8, early_stop=True)
    assert state.stopped_early and len(state.answers) == 20
    assert "early_stop" in state.flags
    off = run(big_bank, lambda item: False, seed=8)
    assert len(off.answers) == 28 and not off.stopped_early


def test_length_is_configurable(big_bank):
    state = run(big_bank, knows_up_to(0.0), seed=1, length=40)
    assert len(state.answers) == 40
    assert state.stage_sizes == (14, 14, 12)


def test_guards(big_bank):
    with pytest.raises(ValueError):
        engine.new_test(big_bank, seed=1, mode="cat")
    with pytest.raises(ValueError):
        engine.new_test(big_bank, seed=1, length=0)
    state = engine.new_test(big_bank, seed=1)
    item = engine.current_item(state, big_bank)
    assert engine.current_item(state, big_bank) == item  # idempotent until answered
    with pytest.raises(ValueError):
        engine.record_answer(state, big_bank, "not-the-item", True)
    state.targets[0] = None
    state.selected.clear()
    with pytest.raises(RuntimeError):
        engine.current_item(state, big_bank)
    assert engine.stage_of(engine.new_test(big_bank, seed=1), 27) == 3


def test_fill_open_selects_what_answering_one_by_one_would(big_bank):
    for seed in (1, 7, 21):
        original = run(big_bank, knows_up_to(0.3), seed=seed)
        state = engine.new_test(big_bank, seed=seed)
        engine.fill_open(state, big_bank)
        assert state.selected == original.selected[:10] and state.answers == []
        for pos in range(10):
            engine.record_answer(state, big_bank, state.selected[pos], original.answers[pos])
        engine.fill_open(state, big_bank)
        assert state.selected == original.selected[:20]


def test_a_linear_form_is_selected_whole_at_the_start_easiest_first(big_bank):
    first, second = (engine.new_test(big_bank, seed=seed, mode="linear") for seed in (1, 2))
    for state in (first, second):
        engine.fill_open(state, big_bank)
        assert len(state.selected) == 28 and state.answers == []
        kinds = Counter(engine.kind_of(big_bank.get(i)) for i in state.selected)
        assert kinds == {f"{t}/{d}": n for (t, d), n in slot_quotas().items()}
    assert first.selected != second.selected  # every session draws its own form
    b = [big_bank.get(i).difficulty_b for i in first.selected]
    assert sum(b[:7]) / 7 < sum(b[-7:]) / 7  # easy to hard
    # Answers never change a linear form: one by one, with any answers, the same items come.
    original = run(big_bank, knows_up_to(-2.0), seed=1, mode="linear")
    assert original.selected == first.selected
    rebuilt = engine.replay_stages(big_bank, {p: (first.selected[p], True) for p in (27, 1, 14)}, seed=1, mode="linear")
    assert rebuilt.selected == first.selected and not rebuilt.finished


def routing(state, upto):
    return {pos: (state.selected[pos], state.answers[pos]) for pos in range(upto)}


def test_replay_stages_rebuilds_closed_parts_and_selects_the_open_one(big_bank):
    original = run(big_bank, knows_up_to(0.3), seed=21)
    rebuilt = engine.replay_stages(big_bank, routing(original, 15), seed=21, mode="adaptive")
    assert rebuilt.selected == original.selected[:20]  # the whole open part is served
    assert rebuilt.answers == original.answers[:10]  # only closed parts are recorded
    assert not rebuilt.finished
    complete = engine.replay_stages(big_bank, routing(original, 28), seed=21, mode="adaptive")
    assert complete.finished and complete.selected == original.selected and complete.answers == original.answers


def test_the_open_part_may_be_answered_in_any_order_with_gaps(big_bank):
    original = run(big_bank, knows_up_to(0.3), seed=21)
    answers = {**routing(original, 10), **{p: (original.selected[p], original.answers[p]) for p in (19, 12, 17)}}
    rebuilt = engine.replay_stages(big_bank, answers, seed=21, mode="adaptive")
    assert rebuilt.selected == original.selected[:20] and len(rebuilt.answers) == 10
    assert not engine.stage_closed(rebuilt, set(answers))
    assert engine.stage_closed(rebuilt, set(answers) | set(range(10, 20)))


def test_a_closed_part_routes_with_the_answers_it_had(big_bank):
    original = run(big_bank, knows_up_to(0.3), seed=21)
    flipped = {pos: (item_id, not correct) for pos, (item_id, correct) in routing(original, 10).items()}
    other = engine.replay_stages(big_bank, flipped, seed=21, mode="adaptive")
    assert other.selected[:10] == original.selected[:10]
    assert other.selected[10:20] != original.selected[10:20]  # routing answers decide the next part


def test_replay_stages_rejects_items_that_do_not_match(big_bank):
    original = run(big_bank, knows_up_to(0.3), seed=21)
    assert engine.replay_stages(big_bank, {0: ("B1-CLZ-999", True)}, seed=21, mode="adaptive") is None
    beyond = {**routing(original, 5), 25: (original.selected[25], True)}  # a later part is not served yet
    assert engine.replay_stages(big_bank, beyond, seed=21, mode="adaptive") is None


@pytest.mark.parametrize("theta", [-1.5, 0.5, 1.5])
def test_real_bank_gives_five_attempts_without_repeats(real_bank, theta):
    """A user retaking from the same browser sees new items for 5 attempts (144-item bank)."""
    seen: dict[str, int] = {}
    for attempt in range(1, 6):
        state = run(real_bank, knows_up_to(theta), seed=500 + attempt, seen=seen)
        assert not set(state.selected) & set(seen), f"attempt {attempt} repeated items"
        assert "repeat" not in state.flags
        seen.update(dict.fromkeys(state.selected, attempt))


# ---- Free navigation ---------------------------------------------------------------------


def answer_n(bank, n, answer=None, **kwargs):
    answer = answer or knows_up_to(0.0)
    state = engine.new_test(bank, **kwargs)
    for _ in range(n):
        item = engine.current_item(state, bank)
        engine.record_answer(state, bank, item.id, answer(item))
    return state


def test_changing_answers_inside_a_part_never_changes_its_items(big_bank):
    flip = {2, 5, 8}
    a = answer_n(big_bank, 10, seed=4)
    b = engine.new_test(big_bank, seed=4)
    for pos in range(10):
        item = engine.current_item(b, big_bank)
        engine.record_answer(b, big_bank, item.id, knows_up_to(0.0)(item) ^ (pos in flip))
    assert a.selected[:10] == b.selected[:10]
