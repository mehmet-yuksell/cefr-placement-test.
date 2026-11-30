"""Rapid-guess detection and effort-moderated scoring (Phase 2)."""

from __future__ import annotations

import random
import sqlite3

import pytest

from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.adapters.tokens import JwtTokenCodec
from placement.config import RAPID_GUESS_THRESHOLDS_S, TEST_LENGTH
from placement.repositories import BankItemRepository
from placement.scoring import (
    InsufficientDataError,
    ScoredResponse,
    effort_summary,
    is_rapid_guess,
    score_responses,
    score_with_effort,
)
from placement.services import NullTelemetry, SeedPolicy, TestService, TestSettings
from tests.support import KEY, FakeClock, device
from tests.test_sql_repository import LEGACY_SCHEMA


def responses(n: int, seed: int = 1) -> list[ScoredResponse]:
    rng = random.Random(seed)
    return [
        ScoredResponse(b=rng.uniform(-2.5, 2.5), correct=rng.random() < 0.6, domain="grammar", tag="Tenses & aspect")
        for _ in range(n)
    ]


def test_thresholds_are_defined_for_every_item_type_in_the_bank(real_bank):
    assert {item.type for item in real_bank.items} <= set(RAPID_GUESS_THRESHOLDS_S)
    assert all(value > 0 for value in RAPID_GUESS_THRESHOLDS_S.values())


def test_is_rapid_guess_uses_the_type_threshold_and_never_flags_unknown_times():
    assert is_rapid_guess("cloze", 1.9)
    assert not is_rapid_guess("cloze", 2.0)
    assert is_rapid_guess("reading", 3.9) and not is_rapid_guess("reading", 4.0)
    assert not is_rapid_guess("cloze", None)
    assert not is_rapid_guess("unknown-type", 0.1)


@pytest.mark.parametrize("seed", range(5))
def test_off_and_flag_modes_give_exactly_the_plain_score(seed):
    rs = responses(28, seed)
    markers = [i % 3 == 0 for i in range(28)]
    plain = score_responses(rs, complete=True)
    off, off_summary = score_with_effort(rs, markers, mode="off", complete=True)
    flag, flag_summary = score_with_effort(rs, markers, mode="flag", complete=True)
    assert off == plain and flag == plain
    assert not off_summary.low_effort  # "off" never warns
    assert flag_summary.n_rapid == 10 and flag_summary.low_effort


def test_exclude_drops_rapid_answers_whether_right_or_wrong():
    rs = responses(28)
    markers = [False] * 28
    fast_right = next(i for i, r in enumerate(rs) if r.correct)
    fast_wrong = next(i for i, r in enumerate(rs) if not r.correct)
    markers[fast_right] = markers[fast_wrong] = True
    result, summary = score_with_effort(rs, markers, mode="exclude", complete=True)
    kept = [r for i, r in enumerate(rs) if i not in (fast_right, fast_wrong)]
    assert result == score_responses(kept, complete=True)
    assert result.n_answered == 26 and summary.n_rapid == 2


def test_excluding_only_fast_correct_answers_would_bias_theta_down():
    """Why both are dropped: removing only the fast *correct* answers lowers theta systematically."""
    rs = responses(28, seed=3)
    markers = [i % 2 == 0 for i in range(28)]
    both = score_with_effort(rs, markers, mode="exclude", complete=True)[0].theta
    only_correct = score_responses([r for r, m in zip(rs, markers) if not (m and r.correct)], complete=True).theta
    assert only_correct < both


def test_exclude_needs_enough_effortful_answers_and_markers_must_match():
    rs = responses(12)
    with pytest.raises(InsufficientDataError):
        score_with_effort(rs, [i < 5 for i in range(12)], mode="exclude", complete=True)
    with pytest.raises(ValueError):
        score_with_effort(rs, [False], mode="off", complete=True)


def test_summary_counts_unknown_times_separately():
    summary = effort_summary([True, False, None, None], "flag")
    assert (summary.n_responses, summary.n_rapid, summary.n_unknown, summary.share) == (4, 1, 2, 0.25)
    assert summary.low_effort  # 25% > 20%
    assert not effort_summary([], "flag").low_effort


# ---- service and storage ---------------------------------------------------------------------------------------


def service_for(tmp_path, real_bank, mode):
    engine = make_engine(f"sqlite:///{(tmp_path / f'{mode}.db').as_posix()}")
    upgrade_database(engine)
    repo = SqlSessionRepository(engine)
    service = TestService(
        repo,
        BankItemRepository(real_bank),
        JwtTokenCodec(KEY),
        hash_key=KEY,
        clock=FakeClock(),
        seeds=SeedPolicy(base=7),
        telemetry=NullTelemetry(),
        settings=TestSettings(rapid_guess_mode=mode),
    )
    return service, repo, engine


def take_test(service, real_bank, *, fast_every: int, fast_ms: int = 300, slow_ms: int = 9000):
    snap = service.start(device("speedy@example.com")).snapshot
    while snap.current_position is not None:
        item = real_bank.get(snap.current_item_id)
        view = service.question(snap.record, item.id)
        option = view.options[snap.answered % 4].id
        ms = fast_ms if snap.answered % fast_every == 0 else slow_ms
        snap = service.answer(
            snap.record,
            position=snap.current_position,
            item_id=item.id,
            option_id=option,
            response_time_ms=ms,
        )
    return service.finish(snap.record, abandon=False)


@pytest.mark.parametrize("mode", ["off", "flag", "exclude"])
def test_modes_end_to_end_through_the_service(tmp_path, real_bank, mode):
    service, repo, engine = service_for(tmp_path, real_bank, mode)
    snap = take_test(service, real_bank, fast_every=3)  # 10 of 28 answers in 0.3 s
    bundle = service.result(repo.get(snap.record.session_id), lang="en")
    effort = bundle.effort
    assert effort is not None and effort.n_rapid == 10 and effort.n_responses == TEST_LENGTH
    stored = repo.get(snap.record.session_id)
    if mode == "off":
        assert not effort.low_effort and "low_effort" not in stored.flags
        assert not any("Low-effort" in n for n in bundle.card.notices)
    else:
        assert effort.low_effort and "low_effort" in stored.flags
        assert any("Low-effort warning: 36%" in n for n in bundle.card.notices)
    expected_n = TEST_LENGTH - 10 if mode == "exclude" else TEST_LENGTH
    assert bundle.result.n_answered == expected_n
    engine.dispose()


def test_off_mode_scores_match_the_plain_engine_score(tmp_path, real_bank):
    from placement import engine as test_engine

    service, repo, db = service_for(tmp_path, real_bank, "off")
    snap = take_test(service, real_bank, fast_every=2)
    bundle = service.result(repo.get(snap.record.session_id), lang="en")
    plain = score_responses(test_engine.scored_responses(snap.state, real_bank), complete=True)
    assert bundle.result == plain
    db.dispose()


def test_first_view_time_survives_answer_changes(tmp_path, real_bank):
    service, repo, engine = service_for(tmp_path, real_bank, "flag")
    snap = service.start(device("change@example.com")).snapshot
    item_id = snap.current_item_id
    options = service.question(snap.record, item_id).options
    snap = service.answer(snap.record, position=0, item_id=item_id, option_id=options[0].id, response_time_ms=800)
    snap = service.answer(snap.record, position=0, item_id=item_id, option_id=options[1].id, response_time_ms=9000)
    (stored,) = repo.answers(snap.record.session_id)
    assert stored.first_response_time_s == 0.8  # the rapid first view is kept
    assert stored.response_time_s == 9.8 and stored.changes == 1
    engine.dispose()


def test_migration_backfills_first_view_time_only_for_unchanged_answers(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(LEGACY_SCHEMA)
        conn.execute("ALTER TABLE responses ADD COLUMN changes INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            "INSERT INTO responses VALUES ('old', 1, 'A1-CLZ-002', 1, 1, 'y', 0, 7.5, '2026-11-01T10:02:00+00:00', 2)"
        )
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    upgrade_database(engine)
    unchanged, changed = SqlSessionRepository(engine).answers("old")
    assert unchanged.first_response_time_s == unchanged.response_time_s == 3.0
    assert changed.first_response_time_s is None  # the first-view time of a changed answer is unknown
    engine.dispose()


def test_migration_freezes_the_routing_answers_of_existing_sessions(tmp_path):
    """Before free navigation a part's answers were locked when it ended, so their correctness routed the test."""
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(LEGACY_SCHEMA)
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    upgrade_database(engine)
    stored = SqlSessionRepository(engine).answers("old")
    assert stored and all(a.routed_correct is a.is_correct for a in stored)
    engine.dispose()
