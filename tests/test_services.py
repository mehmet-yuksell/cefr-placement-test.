"""Application service: the test-taker's use cases end to end (real bank, SQLite, real tokens)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.adapters.tokens import JwtTokenCodec
from placement.config import MIN_ITEMS_FOR_RESULT, TEST_LENGTH
from placement.errors import (
    AuthenticationError,
    FeatureDisabledError,
    InvalidAnswerError,
    InvalidStageTransitionError,
    PermissionDeniedError,
    PreconditionFailedError,
    ResumableSessionExistsError,
    SessionClosedError,
    SessionExpiredError,
    SessionUnrecoverableError,
)
from placement.models import UNSURE
from placement.repositories import BankItemRepository
from placement.services import NullTelemetry, SeedPolicy, TestService, TestSettings
from placement.services.presentation import UNSURE_OPTION_ID
from tests.support import KEY, FakeClock, device

USER = device("ali")


@pytest.fixture
def env(tmp_path, real_bank):
    engine = make_engine(f"sqlite:///{tmp_path / 's.db'}")
    upgrade_database(engine)
    repo = SqlSessionRepository(engine)
    clock = FakeClock()
    service = TestService(
        repo,
        BankItemRepository(real_bank),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=clock,
        seeds=SeedPolicy(base=42),
        telemetry=NullTelemetry(),
        settings=TestSettings(),
    )
    yield service, repo, clock, real_bank
    engine.dispose()


def option_for(service, record, bank, item_id, *, correct: bool) -> str:
    """The id of the key (or of a distractor) as the client would see it."""
    view = service.question(record, item_id)
    key = bank.get(item_id).correct_answer
    return next(o.id for o in view.options if (o.text == key) == correct)


def answer_at(service, snapshot, bank, position, *, correct=True, ms=3000):
    item_id = snapshot.state.selected[position]
    option = option_for(service, snapshot.record, bank, item_id, correct=correct)
    return service.answer(snapshot.record, position=position, item_id=item_id, option_id=option, response_time_ms=ms)


def answer_current(service, snapshot, bank, *, correct=True):
    return answer_at(service, snapshot, bank, snapshot.current_position, correct=correct)


def run_to(service, snapshot, bank, n):
    """Answer in order up to ``n`` answers; at the full length, also finish the test."""
    while snapshot.answered < n and snapshot.current_position is not None:
        snapshot = answer_current(service, snapshot, bank, correct=snapshot.answered % 3 != 0)
    if snapshot.ready_to_finish and n >= TEST_LENGTH:
        snapshot = service.finish(snapshot.record, abandon=False)
    return snapshot


def test_full_test_completes_scores_and_persists(env):
    service, repo, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, TEST_LENGTH)
    assert snap.finished and snap.record.status == "completed"
    stored = repo.get(snap.record.session_id)
    assert stored.level is not None and stored.scaled_score is not None
    bundle = service.result(stored, lang="tr")
    assert bundle.card is not None and bundle.result.complete
    assert bundle.result.level == stored.level and bundle.answered == TEST_LENGTH
    assert bundle.n_correct == sum(1 for a in repo.answers(stored.session_id) if a.is_correct)


def test_the_default_linear_form_opens_every_question_at_once(env):
    service, repo, _, bank = env
    snap = service.start(USER).snapshot
    assert snap.record.mode == "linear" and len(snap.served) == TEST_LENGTH
    served = list(snap.state.selected)
    for position in (27, 1, 14):  # the last question first, then anywhere
        snap = answer_at(service, snap, bank, position, correct=False)
        assert snap.stage_completed is None and snap.state.selected == served
    assert snap.current_position == 0 and not snap.ready_to_finish
    snap = answer_at(service, snap, bank, 27, correct=True)  # change it again
    assert repo.answers(snap.record.session_id)[-1].changes == 1
    for position in range(TEST_LENGTH):
        if position not in snap.by_position:
            snap = answer_at(service, snap, bank, position)
    assert snap.ready_to_finish and snap.state.selected == served and snap.stage_completed is None
    assert all(a.routed_correct is not None for a in repo.answers(snap.record.session_id))
    assert service.finish(snap.record, abandon=False).record.status == "completed"


def test_an_adaptive_part_is_served_in_full_and_answered_in_any_order(env):
    service, repo, _, bank = env
    snap = service.start(USER, mode="adaptive").snapshot
    assert [p.position for p in snap.served] == list(range(10)) and snap.current_position == 0
    for position in (9, 3, 0):
        snap = answer_at(service, snap, bank, position)
        assert snap.stage_completed is None and len(snap.served) == 10
    assert snap.current_position == 1 and snap.answered == 3
    for position in (1, 2, 4, 5, 6, 7):
        snap = answer_at(service, snap, bank, position)
    snap = answer_at(service, snap, bank, 8)  # the last missing answer routes the test
    assert snap.stage_completed == 1 and len(snap.served) == 20 and snap.current_position == 10
    stored = repo.answers(snap.record.session_id)
    assert all(a.routed_correct == a.is_correct for a in stored)
    assert all(p.editable for p in snap.served)


def test_closed_parts_stay_editable_without_changing_later_items(env):
    service, repo, _, bank = env
    snap = run_to(service, service.start(USER, mode="adaptive").snapshot, bank, 15)
    served = list(snap.state.selected)
    first = snap.by_position[0]
    snap = answer_at(service, snap, bank, 0, correct=not first.is_correct, ms=1000)
    reloaded = service.snapshot(repo.get(snap.record.session_id))
    assert reloaded.state.selected == served  # part 2 was routed with the answer part 1 had then
    stored = repo.answers(snap.record.session_id)[0]
    assert stored.is_correct is (not first.is_correct) and stored.routed_correct is first.is_correct
    assert stored.changes == 1


def test_finishing_needs_every_answer_and_answers_stay_editable_until_then(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, TEST_LENGTH - 1)
    assert not snap.ready_to_finish
    with pytest.raises(InvalidStageTransitionError, match="not every question"):
        service.finish(snap.record, abandon=False)
    snap = answer_current(service, snap, bank)
    assert snap.ready_to_finish and snap.record.status == "in_progress" and snap.current_position is None
    snap = answer_at(service, snap, bank, 2, correct=True)  # still editable, even in the first part
    closed = service.finish(snap.record, abandon=False)
    assert closed.record.status == "completed"
    bundle = service.result(closed.record, lang="en")
    assert bundle.result.complete and bundle.n_correct == sum(a.is_correct for a in closed.answers)


def test_back_and_change_within_the_part_updates_state_and_storage(env):
    service, repo, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, 4)
    target = snap.answers[1]
    wrong = option_for(service, snap.record, bank, target.item_id, correct=not target.is_correct)
    snap = service.answer(snap.record, position=1, item_id=target.item_id, option_id=wrong, response_time_ms=2000)
    assert snap.by_position[1].is_correct is (not target.is_correct)
    stored = repo.answers(snap.record.session_id)[1]
    assert stored.changes == 1 and stored.response_time_s == target.response_time_s + 2.0
    assert repo.exposure_counts()[target.item_id] == 1
    assert service.question(snap.record, target.item_id).selected_option_id == wrong


def test_changed_answers_survive_a_reload_with_the_same_items(env):
    service, repo, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, 6)
    target = snap.answers[2]
    other = option_for(service, snap.record, bank, target.item_id, correct=not target.is_correct)
    snap = service.answer(snap.record, position=2, item_id=target.item_id, option_id=other, response_time_ms=1)
    reloaded = service.snapshot(repo.get(snap.record.session_id))
    assert reloaded.state.selected == snap.state.selected
    assert reloaded.answers == snap.answers
    assert reloaded.current_item_id == snap.current_item_id


def test_result_uses_the_changed_answers(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, 3)
    for pos in range(3):  # make the first three answers correct after all
        a = snap.answers[pos]
        if not a.is_correct:
            snap = service.answer(
                snap.record,
                position=pos,
                item_id=a.item_id,
                option_id=option_for(service, snap.record, bank, a.item_id, correct=True),
                response_time_ms=1,
            )
    assert all(snap.by_position[pos].is_correct for pos in range(3))


def test_future_positions_and_wrong_items_are_rejected(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER, mode="adaptive").snapshot, bank, 2)
    with pytest.raises(InvalidStageTransitionError, match="not been reached"):
        service.answer(
            snap.record, position=15, item_id=snap.current_item_id, option_id=UNSURE_OPTION_ID, response_time_ms=1
        )
    other = next(i.id for i in bank.items if i.id not in snap.state.selected)
    with pytest.raises(InvalidStageTransitionError):
        service.answer(snap.record, position=2, item_id=other, option_id=UNSURE_OPTION_ID, response_time_ms=1)
    with pytest.raises(PermissionDeniedError):
        service.question(snap.record, other)  # an unserved item is never shown
    with pytest.raises(InvalidAnswerError):
        service.answer(snap.record, position=2, item_id=snap.current_item_id, option_id="nope", response_time_ms=1)


def test_duplicate_delivery_is_idempotent(env):
    service, repo, _, bank = env
    snap = service.start(USER).snapshot
    item_id = snap.current_item_id
    option = option_for(service, snap.record, bank, item_id, correct=True)
    first = service.answer(snap.record, position=0, item_id=item_id, option_id=option, response_time_ms=1)
    again = service.answer(first.record, position=0, item_id=item_id, option_id=option, response_time_ms=1)
    assert again.record.version == first.record.version
    assert len(repo.answers(snap.record.session_id)) == 1


def test_stale_if_match_version_is_rejected(env):
    service, _, _, bank = env
    snap = answer_current(service, service.start(USER).snapshot, bank)
    with pytest.raises(PreconditionFailedError):
        service.answer(
            snap.record,
            position=1,
            item_id=snap.current_item_id,
            option_id=UNSURE_OPTION_ID,
            response_time_ms=1,
            expected_version=0,
        )


def test_unsure_is_stored_and_scored_wrong(env):
    service, repo, _, _ = env
    snap = service.start(USER).snapshot
    snap = service.answer(
        snap.record, position=0, item_id=snap.current_item_id, option_id=UNSURE_OPTION_ID, response_time_ms=1
    )
    stored = repo.answers(snap.record.session_id)[0]
    assert stored.chosen_option == UNSURE and stored.is_correct is False


def test_quitting_early_gives_no_result_then_retake_uses_new_items(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, 3)
    closed = service.finish(snap.record, abandon=True)
    assert closed.record.status == "abandoned"
    bundle = service.result(closed.record, lang="en")
    assert bundle.result is None and bundle.answered == 3 and bundle.min_items == MIN_ITEMS_FOR_RESULT
    retake = service.start(USER).snapshot
    assert retake.record.attempt_no == 2
    assert retake.current_item_id not in snap.state.selected[:3]


def test_partial_result_after_ten_answers(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, MIN_ITEMS_FOR_RESULT)
    closed = service.finish(snap.record, abandon=True)
    bundle = service.result(closed.record, lang="tr")
    assert bundle.result is not None and not bundle.result.complete
    assert any(str(TEST_LENGTH) in line for line in bundle.card.confidence)


def test_finishing_unfinished_test_without_abandon_is_refused_and_finish_is_idempotent(env):
    service, _, _, bank = env
    snap = run_to(service, service.start(USER).snapshot, bank, 2)
    with pytest.raises(InvalidStageTransitionError):
        service.finish(snap.record, abandon=False)
    closed = service.finish(snap.record, abandon=True)
    assert service.finish(closed.record, abandon=True).record.version == closed.record.version
    with pytest.raises(SessionClosedError):
        service.answer(closed.record, position=2, item_id="A1-CLZ-001", option_id=UNSURE_OPTION_ID, response_time_ms=1)


def test_second_full_attempt_sees_no_repeated_items(env):
    service, _, _, bank = env
    first = run_to(service, service.start(USER).snapshot, bank, TEST_LENGTH)
    second = run_to(service, service.start(USER).snapshot, bank, TEST_LENGTH)
    assert second.record.attempt_no == 2
    assert not set(first.state.selected) & set(second.state.selected)


def test_unfinished_test_blocks_a_silent_restart_and_resumes_with_its_token(env):
    service, _, _, bank = env
    started = service.start(USER)
    snap = run_to(service, started.snapshot, bank, 4)
    with pytest.raises(ResumableSessionExistsError) as info:
        service.start(USER, resume_token=started.token.token)
    assert info.value.extensions == {"answered": 4, "length": TEST_LENGTH, "can_resume": True}
    resumed = service.start(USER, resume=True, resume_token=started.token.token)
    assert resumed.resumed and resumed.snapshot.record.session_id == snap.record.session_id
    assert resumed.snapshot.state.selected == snap.state.selected
    assert resumed.snapshot.time_spent_s == pytest.approx(12.0)
    with pytest.raises(AuthenticationError):  # resuming rotated the token
        service.authorize(started.token.token)
    assert service.authorize(resumed.token.token).session_id == snap.record.session_id


def test_another_browser_cannot_resume_someone_elses_test(env):
    service, _, _, _ = env
    started = service.start(USER)
    with pytest.raises(ResumableSessionExistsError) as info:
        service.start(USER)
    assert info.value.extensions["can_resume"] is False
    with pytest.raises(PermissionDeniedError):
        service.start(USER, resume=True, resume_token=None)
    other = service.start(device("veli@example.com"))
    with pytest.raises(PermissionDeniedError):  # a valid token of another session does not help
        service.start(USER, resume=True, resume_token=other.token.token)
    fresh = service.start(USER, force_new=True)
    assert fresh.snapshot.record.attempt_no == 2
    with pytest.raises(AuthenticationError):
        service.authorize("not-a-token")
    assert service.authorize(started.token.token).status == "abandoned"


def test_idle_sessions_expire_and_do_not_block_a_new_start(env):
    service, repo, clock, bank = env
    started = service.start(USER)
    run_to(service, started.snapshot, bank, 2)
    clock.advance(hours=3)
    with pytest.raises(SessionExpiredError):
        service.authorize(started.token.token)
    assert repo.get(started.snapshot.record.session_id).status == "timeout"
    assert service.start(USER).snapshot.record.attempt_no == 2


def test_periodic_sweep_expires_idle_sessions(env):
    service, repo, clock, _ = env
    started = service.start(USER)
    clock.advance(hours=1)
    assert service.expire_idle_sessions() == 0
    clock.advance(hours=2)
    assert service.expire_idle_sessions() == 1
    assert repo.get(started.snapshot.record.session_id).status == "timeout"


def test_fixed_form_is_disabled_unless_allowed(env, tmp_path, real_bank):
    service, repo, clock, _ = env
    with pytest.raises(FeatureDisabledError):
        service.start(USER, mode="fixed")
    allowed = TestService(
        repo,
        BankItemRepository(real_bank),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=clock,
        seeds=SeedPolicy(base=1),
        telemetry=NullTelemetry(),
        settings=TestSettings(allow_fixed_mode=True),
    )
    assert allowed.start(device("fix@example.com"), mode="fixed").snapshot.record.mode == "fixed"


def test_options_are_shuffled_per_session_with_session_bound_ids(env, real_bank):
    _, repo, clock, bank = env
    service = TestService(
        repo,
        BankItemRepository(real_bank),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=clock,
        seeds=SeedPolicy(),
        telemetry=NullTelemetry(),
        settings=TestSettings(),
    )
    a = service.start(device("a@example.com")).snapshot
    b = service.start(device("b@example.com")).snapshot
    view_a = service.question(a.record, a.current_item_id)
    assert {o.text for o in view_a.options} == set(bank.get(a.current_item_id).options)
    if a.current_item_id == b.current_item_id:
        ids_b = {o.id for o in service.question(b.record, b.current_item_id).options}
        assert not {o.id for o in view_a.options} & ids_b
    assert view_a.is_current and view_a.editable is True and view_a.selected_option_id is None


def test_resume_fails_cleanly_when_the_bank_lost_an_answered_item(env, real_bank):
    service, repo, clock, bank = env
    started = service.start(USER)
    snap = run_to(service, started.snapshot, bank, 2)
    gone = snap.answers[0].item_id

    class ShrunkBank(BankItemRepository):
        def contains(self, item_id: str) -> bool:
            return item_id != gone

    shrunk = TestService(
        repo,
        ShrunkBank(real_bank),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=clock,
        seeds=SeedPolicy(base=42),
        telemetry=NullTelemetry(),
        settings=TestSettings(),
    )
    with pytest.raises(SessionUnrecoverableError):
        shrunk.start(USER, resume=True, resume_token=started.token.token)


def test_resume_ignores_item_version_changes(env, real_bank):
    service, repo, clock, bank = env
    started = service.start(USER)
    snap = run_to(service, started.snapshot, bank, 3)
    bumped = type(real_bank)([replace(i, version=i.version + 1) for i in real_bank.items], real_bank.passages)
    other = TestService(
        repo,
        BankItemRepository(bumped),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=clock,
        seeds=SeedPolicy(base=42),
        telemetry=NullTelemetry(),
        settings=TestSettings(),
    )
    resumed = other.start(USER, resume=True, resume_token=started.token.token)
    assert resumed.snapshot.state.selected[:3] == snap.state.selected[:3]
