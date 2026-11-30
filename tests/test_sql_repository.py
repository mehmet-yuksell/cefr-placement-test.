"""SQL session repository: lifecycle, privacy, migrations and concurrency.

Runs against SQLite by default. Set ``PLACEMENT_TEST_DATABASE_URL`` (e.g.
``postgresql+psycopg://placement:placement@localhost:5432/placement_test``)
to run the same tests against PostgreSQL as well.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect

from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.errors import ConcurrencyConflictError, SessionClosedError
from placement.models import Result
from placement.repositories import AnswerRecord, NewSession
from placement.security import digest, hash_email
from tests.support import KEY, postgres_url, reset_postgres

T0 = datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


def new_session(user: str = "ali@example.com", *, sid: str = "s1", token: str = "tok") -> NewSession:
    return NewSession(
        session_id=sid,
        user_hash=hash_email(user, KEY),
        mode="adaptive",
        seed_base=None,
        random_seed=1234,
        test_length=28,
        resume_token_hash=digest(token),
        started_at=T0,
    )


def answer(position: int, item_id: str = "A1-CLZ-001", *, correct: bool = True) -> AnswerRecord:
    return AnswerRecord(position, item_id, 1, 1, "opt", correct, 4.5, 0, T0 + timedelta(seconds=position))


def _sqlite_repo(path: str) -> SqlSessionRepository:
    engine = make_engine(f"sqlite:///{path}")
    upgrade_database(engine)
    return SqlSessionRepository(engine)


@pytest.fixture(params=["sqlite", "postgresql"])
def repo(request: pytest.FixtureRequest, tmp_path):
    if request.param == "sqlite":
        repo = _sqlite_repo(str(tmp_path / "t.db"))
        yield repo
        repo.engine.dispose()
        return
    url = postgres_url()
    if url is None:
        pytest.skip("PLACEMENT_TEST_DATABASE_URL is not set")
    engine = make_engine(url)
    reset_postgres(engine)
    upgrade_database(engine)
    yield SqlSessionRepository(engine)
    engine.dispose()


def test_session_lifecycle(repo):
    s = repo.start_attempt(new_session())
    assert (s.attempt_no, s.status, s.version, s.seed) == (1, "in_progress", 0, 1234)
    s = repo.add_answer("s1", s.version, answer(0))
    s = repo.add_answer("s1", s.version, answer(1, "A1-CLZ-002", correct=False))
    assert s.version == 2
    assert [a.item_id for a in repo.answers("s1")] == ["A1-CLZ-001", "A1-CLZ-002"]
    assert repo.exposure_counts() == {"A1-CLZ-001": 1, "A1-CLZ-002": 1}
    result = Result(0.1, 0.5, "B1", 50, {}, None, 2, True, {}, [])
    done = repo.finish(
        "s1",
        s.version,
        status="completed",
        result=result,
        flags=["repeat"],
        engine_state_json="{}",
        finished_at=T0 + timedelta(minutes=9),
    )
    assert (done.status, done.level, done.flags, done.completed_at) == (
        "completed",
        "B1",
        ("repeat",),
        T0 + timedelta(minutes=9),
    )
    with pytest.raises(SessionClosedError):
        repo.add_answer("s1", done.version, answer(2))


def test_next_attempt_abandons_the_unfinished_one_and_keeps_exposure_history(repo):
    first = repo.start_attempt(new_session(sid="s1"))
    repo.add_answer("s1", first.version, answer(0, "B1-CLZ-001"))
    second = repo.start_attempt(new_session(sid="s2"))
    assert second.attempt_no == 2
    assert repo.get("s1").status == "abandoned"
    assert repo.latest_in_progress(second.user_hash).session_id == "s2"
    assert repo.seen_items(second.user_hash) == {"B1-CLZ-001": 1}
    assert repo.seen_items(second.user_hash, before_attempt=1) == {}


def test_change_answer_updates_in_place_without_counting_exposure_again(repo):
    s = repo.start_attempt(new_session())
    s = repo.add_answer("s1", s.version, answer(0, correct=False))
    s = repo.change_answer(
        "s1",
        s.version,
        position=0,
        item_id="A1-CLZ-001",
        chosen_option="other",
        is_correct=True,
        extra_time_s=2.0,
        changed_at=T0 + timedelta(minutes=1),
    )
    (a,) = repo.answers("s1")
    assert (a.chosen_option, a.is_correct, a.response_time_s, a.changes) == ("other", True, 6.5, 1)
    assert repo.exposure_counts() == {"A1-CLZ-001": 1}
    with pytest.raises(ConcurrencyConflictError):  # wrong item at that position: nothing changes
        repo.change_answer(
            "s1", s.version, position=0, item_id="X", chosen_option="o", is_correct=False, extra_time_s=0, changed_at=T0
        )
    assert repo.get("s1").version == s.version


def test_stale_version_is_rejected_and_writes_nothing(repo):
    s = repo.start_attempt(new_session())
    repo.add_answer("s1", s.version, answer(0))
    with pytest.raises(ConcurrencyConflictError):
        repo.add_answer("s1", s.version, answer(1, "A1-CLZ-002"))  # version 0 is stale now
    assert len(repo.answers("s1")) == 1
    assert repo.exposure_counts() == {"A1-CLZ-001": 1}


def test_answering_a_position_twice_is_a_conflict(repo):
    s = repo.start_attempt(new_session())
    s = repo.add_answer("s1", s.version, answer(0))
    with pytest.raises(ConcurrencyConflictError):
        repo.add_answer("s1", s.version, answer(0))
    assert repo.get("s1").version == s.version


def test_resume_token_is_stored_only_as_a_hash(repo):
    s = repo.start_attempt(new_session(token="secret-token"))
    assert s.resume_token_hash == digest("secret-token")
    s = repo.touch("s1", s.version, resume_token_hash=digest("rotated"), at=T0 + timedelta(minutes=5))
    assert s.resume_token_hash == digest("rotated")
    assert s.last_activity_at == T0 + timedelta(minutes=5)


def test_expire_idle_marks_only_old_in_progress_sessions(repo):
    old = repo.start_attempt(new_session("a@x.io", sid="old"))
    repo.start_attempt(new_session("b@x.io", sid="new"))
    repo.touch("new", 0, resume_token_hash="h", at=T0 + timedelta(hours=3))
    assert repo.expire_idle(T0 + timedelta(hours=2), at=T0 + timedelta(hours=3)) == 1
    assert repo.get("old").status == "timeout" and repo.get("old").version == old.version + 1
    assert repo.get("new").status == "in_progress"


def test_listing_counting_and_streaming_exports(repo):
    s = repo.start_attempt(new_session("a@x.io", sid="a"))
    repo.add_answer("a", s.version, answer(0))
    repo.start_attempt(new_session("b@x.io", sid="b"))
    assert repo.count_sessions() == 2
    assert [r.session_id for r in repo.list_sessions(limit=1, offset=1)] in (["a"], ["b"])
    exported = list(repo.iter_answers())
    assert [(e.session_id, e.answer.position) for e in exported] == [("a", 0)]
    repo.ping()


def test_no_plaintext_email_in_database(tmp_path):
    path = tmp_path / "p.db"
    repo = _sqlite_repo(str(path))
    repo.start_attempt(new_session("Ayse.Yilmaz@Example.com"))
    repo.engine.dispose()
    raw = b"".join(p.read_bytes() for p in tmp_path.iterdir())
    assert b"ayse" not in raw.lower() and b"example.com" not in raw.lower()


LEGACY_SCHEMA = """
CREATE TABLE sessions (session_id TEXT PRIMARY KEY, user_hash TEXT NOT NULL, attempt_no INTEGER NOT NULL,
    mode TEXT NOT NULL, seed INTEGER NOT NULL, test_length INTEGER NOT NULL, status TEXT NOT NULL,
    started_at TEXT NOT NULL, last_activity_at TEXT NOT NULL, completed_at TEXT, theta REAL, se REAL, level TEXT,
    scaled_score INTEGER, flags_json TEXT NOT NULL DEFAULT '[]', engine_json TEXT);
CREATE INDEX sessions_user ON sessions (user_hash);
CREATE TABLE responses (session_id TEXT NOT NULL REFERENCES sessions (session_id), position INTEGER NOT NULL,
    item_id TEXT NOT NULL, item_version INTEGER NOT NULL, stage INTEGER NOT NULL, chosen_option TEXT NOT NULL,
    is_correct INTEGER NOT NULL, response_time_s REAL NOT NULL, answered_at TEXT NOT NULL,
    PRIMARY KEY (session_id, position));
CREATE TABLE item_exposure (item_id TEXT PRIMARY KEY, count INTEGER NOT NULL);
INSERT INTO sessions VALUES ('old', 'h', 1, 'adaptive', 7, 28, 'in_progress', '2026-11-01T10:00:00+00:00',
    '2026-11-01T10:05:00+00:00', NULL, NULL, NULL, NULL, NULL, '[]', NULL);
INSERT INTO responses VALUES ('old', 0, 'A1-CLZ-001', 1, 1, 'x', 1, 3.0, '2026-11-01T10:01:00+00:00');
INSERT INTO item_exposure VALUES ('A1-CLZ-001', 1);
"""


def test_streamlit_era_database_is_upgraded_in_place(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(LEGACY_SCHEMA)
    repo = _sqlite_repo(str(path))
    columns = {c["name"] for c in inspect(repo.engine).get_columns("sessions")}
    assert {"version", "resume_token_hash"} <= columns
    assert "changes" in {c["name"] for c in inspect(repo.engine).get_columns("responses")}
    old = repo.get("old")
    assert (old.version, old.started_at) == (0, datetime(2026, 11, 1, 10, 0, tzinfo=UTC))
    assert repo.answers("old")[0].changes == 0
    upgrade_database(repo.engine)  # idempotent
    repo.add_answer("old", 0, answer(1, "A1-CLZ-002"))
    assert repo.exposure_counts()["A1-CLZ-001"] == 1


def test_parallel_writers_on_separate_sessions_lose_nothing(tmp_path):
    repo = _sqlite_repo(str(tmp_path / "par.db"))
    n_threads, n_answers = 8, 40
    for t in range(n_threads):
        repo.start_attempt(new_session(f"u{t}@x.io", sid=f"s{t}"))
    errors: list[BaseException] = []

    def worker(t: int) -> None:
        try:
            version = 0
            for pos in range(n_answers):
                version = repo.add_answer(f"s{t}", version, answer(pos, f"I-{pos:03d}")).version
        except Exception as exc:  # noqa: BLE001 - any failure in a worker is reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert errors == []
    assert sum(len(repo.answers(f"s{t}")) for t in range(n_threads)) == n_threads * n_answers
    assert set(repo.exposure_counts().values()) == {n_threads}


def test_racing_writers_on_one_session_exactly_one_wins(tmp_path):
    repo = _sqlite_repo(str(tmp_path / "race.db"))
    repo.start_attempt(new_session())
    barrier = threading.Barrier(6)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait()
        try:
            repo.add_answer("s1", 0, answer(0, f"I-{i}"))
            outcome = "ok"
        except ConcurrencyConflictError:
            outcome = "conflict"
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert sorted(outcomes) == ["conflict"] * 5 + ["ok"]
    assert len(repo.answers("s1")) == 1 and repo.get("s1").version == 1


def test_racing_starts_for_one_user_get_distinct_attempts_and_one_survivor(tmp_path):
    repo = _sqlite_repo(str(tmp_path / "starts.db"))
    barrier = threading.Barrier(5)

    def worker(i: int) -> None:
        barrier.wait()
        repo.start_attempt(new_session(sid=f"s{i}"))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    records = repo.list_sessions(limit=10, offset=0)
    assert sorted(r.attempt_no for r in records) == [1, 2, 3, 4, 5]
    assert [r.status for r in records].count("in_progress") == 1
