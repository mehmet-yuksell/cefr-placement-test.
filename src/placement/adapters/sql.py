"""SQLAlchemy 2.0 (Core) implementation of the session repository.

One implementation serves SQLite (local development, single node) and
PostgreSQL (``postgresql+psycopg://``, multi-instance deployments). The table
layout is the one the original Streamlit app created, so an existing
``data/placement.db`` keeps working after the Alembic baseline migration.

SQLite specifics:

* WAL journal, ``busy_timeout`` and foreign keys are set on every connection;
* write transactions start with ``BEGIN IMMEDIATE``. With the default deferred
  ``BEGIN`` two writers can both take a read lock and then deadlock when
  upgrading it, and SQLite reports that as "database is locked" immediately,
  without honouring the busy timeout. Taking the write lock up front makes
  concurrent writers queue instead.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Dialect,
    Engine,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Row,
    String,
    Table,
    Text,
    create_engine,
    event,
    false,
    func,
    make_url,
    select,
    text,
    update,
)
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator, TypeEngine

from placement.errors import (
    ConcurrencyConflictError,
    SessionClosedError,
    SessionNotFoundError,
)
from placement.models import Result, SessionMode, SessionStatus
from placement.repositories import (
    AbstractSessionRepository,
    AnswerRecord,
    ExportedAnswer,
    NewSession,
    SessionRecord,
    ShareRecord,
)

BUSY_TIMEOUT_MS = 5000
START_RETRIES = 3


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC datetimes.

    PostgreSQL stores ``timestamptz``. SQLite has no datetime type, so values
    are ISO 8601 text, the format the original app wrote (lexicographic order
    equals time order because every value is UTC).
    """

    impl = String(40)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[datetime] | TypeEngine[str]:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(DateTime(timezone=True))
        return dialect.type_descriptor(String(40))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not stored; use UTC-aware values")
        value = value.astimezone(UTC)
        return value if dialect.name == "postgresql" else value.isoformat()

    def process_result_value(self, value: object, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


metadata = MetaData()

sessions = Table(
    "sessions",
    metadata,
    Column("session_id", String(64), primary_key=True),
    Column("user_hash", String(64), nullable=False),
    Column("attempt_no", Integer, nullable=False),
    Column("mode", String(16), nullable=False),
    Column("seed", BigInteger, nullable=False),
    Column("test_length", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("started_at", UTCDateTime, nullable=False),
    Column("last_activity_at", UTCDateTime, nullable=False),
    Column("completed_at", UTCDateTime),
    Column("theta", Float),
    Column("se", Float),
    Column("level", String(2)),
    Column("scaled_score", Integer),
    Column("flags_json", Text, nullable=False, server_default="[]"),
    Column("engine_json", Text),
    Column("resume_token_hash", String(64)),
    Column("version", Integer, nullable=False, server_default="0"),
    # Whether the session started with a listening quota (migration 0004); replay uses the same quotas.
    Column("listening", Boolean, nullable=False, server_default=false()),
    Index("sessions_user", "user_hash"),
    Index("sessions_user_attempt", "user_hash", "attempt_no", unique=True),
    Index("sessions_status_activity", "status", "last_activity_at"),
)

responses = Table(
    "responses",
    metadata,
    Column("session_id", String(64), ForeignKey("sessions.session_id"), nullable=False),
    Column("position", Integer, nullable=False),
    Column("item_id", String(32), nullable=False),
    Column("item_version", Integer, nullable=False),
    Column("stage", Integer, nullable=False),
    Column("chosen_option", Text, nullable=False),
    Column("is_correct", Integer, nullable=False),
    Column("response_time_s", Float, nullable=False),
    Column("answered_at", UTCDateTime, nullable=False),
    Column("changes", Integer, nullable=False, server_default="0"),
    # Time of the first view only; never updated when the answer is changed (migration 0003).
    Column("first_response_time_s", Float),
    # Clip plays reported with the answer (NULL for items without audio).
    Column("play_count", Integer),
    # Correctness when the answer's part ended and routed the test; NULL while the part is open (migration 0006).
    Column("routed_correct", Integer),
    PrimaryKeyConstraint("session_id", "position"),
)

item_exposure = Table(
    "item_exposure",
    metadata,
    Column("item_id", String(32), primary_key=True),
    Column("count", Integer, nullable=False),
)

shares = Table(
    "shares",
    metadata,
    Column("share_id", String(64), primary_key=True),
    Column("session_id", String(64), ForeignKey("sessions.session_id"), nullable=False),
    Column("created_at", UTCDateTime, nullable=False),
    Column("revoked_at", UTCDateTime),
    Index("shares_session", "session_id"),
)


def make_engine(url: str, *, echo: bool = False, pool_size: int = 5) -> Engine:
    """Create an engine with the per-dialect settings described in the module docstring."""
    if url.startswith("sqlite"):
        in_memory = url in ("sqlite://", "sqlite:///:memory:")
        database = make_url(url).database
        if not in_memory and database:
            Path(database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            echo=echo,
            connect_args={"check_same_thread": False, "timeout": BUSY_TIMEOUT_MS / 1000},
            # An in-memory database exists per connection, so all threads must share one.
            poolclass=StaticPool if in_memory else None,
        )

        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_connection: object, _record: object) -> None:
            # Let SQLAlchemy (the "begin" hook below) emit BEGIN instead of the driver.
            dbapi_connection.isolation_level = None  # type: ignore[attr-defined]
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
            cursor.execute("PRAGMA foreign_keys = ON")
            if not in_memory:
                cursor.execute("PRAGMA journal_mode = WAL")
                cursor.execute("PRAGMA synchronous = NORMAL")
            cursor.close()

        @event.listens_for(engine, "begin")
        def _on_begin(conn: Connection) -> None:
            mode = conn.get_execution_options().get("sqlite_begin", "DEFERRED")
            conn.exec_driver_sql(f"BEGIN {mode}")

        return engine
    return create_engine(url, echo=echo, pool_pre_ping=True, pool_size=pool_size, max_overflow=pool_size * 2)


def _to_session(row: Row[tuple[object, ...]]) -> SessionRecord:
    m = row._mapping
    return SessionRecord(
        session_id=str(m["session_id"]),
        user_hash=str(m["user_hash"]),
        attempt_no=int(cast(int, m["attempt_no"])),
        mode=cast(SessionMode, m["mode"]),
        seed=int(cast(int, m["seed"])),
        test_length=int(cast(int, m["test_length"])),
        status=cast(SessionStatus, m["status"]),
        started_at=cast(datetime, m["started_at"]),
        last_activity_at=cast(datetime, m["last_activity_at"]),
        completed_at=cast("datetime | None", m["completed_at"]),
        theta=cast("float | None", m["theta"]),
        se=cast("float | None", m["se"]),
        level=cast("str | None", m["level"]),
        scaled_score=cast("int | None", m["scaled_score"]),
        flags=tuple(json.loads(str(m["flags_json"] or "[]"))),
        resume_token_hash=cast("str | None", m["resume_token_hash"]),
        version=int(cast(int, m["version"])),
        listening=bool(m["listening"]),
    )


def _to_answer(row: Row[tuple[object, ...]]) -> AnswerRecord:
    m = row._mapping
    return AnswerRecord(
        position=int(cast(int, m["position"])),
        item_id=str(m["item_id"]),
        item_version=int(cast(int, m["item_version"])),
        stage=int(cast(int, m["stage"])),
        chosen_option=str(m["chosen_option"]),
        is_correct=bool(m["is_correct"]),
        response_time_s=float(cast(float, m["response_time_s"])),
        changes=int(cast(int, m["changes"])),
        first_response_time_s=cast("float | None", m["first_response_time_s"]),
        play_count=cast("int | None", m["play_count"]),
        routed_correct=None if m["routed_correct"] is None else bool(m["routed_correct"]),
        answered_at=cast(datetime, m["answered_at"]),
    )


def _to_share(row: Row[tuple[object, ...]]) -> ShareRecord:
    m = row._mapping
    return ShareRecord(
        share_id=str(m["share_id"]),
        session_id=str(m["session_id"]),
        created_at=cast(datetime, m["created_at"]),
        revoked_at=cast("datetime | None", m["revoked_at"]),
    )


class SqlSessionRepository(AbstractSessionRepository):
    """Session repository over a SQLAlchemy engine (SQLite or PostgreSQL)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._is_sqlite = engine.dialect.name == "sqlite"
        self._writer = engine.execution_options(sqlite_begin="IMMEDIATE") if self._is_sqlite else engine

    @property
    def engine(self) -> Engine:
        return self._engine

    @contextmanager
    def _write(self) -> Iterator[Connection]:
        with self._writer.begin() as conn:
            yield conn

    @contextmanager
    def _read(self) -> Iterator[Connection]:
        with self._engine.connect() as conn:
            yield conn

    # ---- helpers -----------------------------------------------------------------------

    def _bump(self, conn: Connection, session_id: str, expected_version: int, at: datetime, **values: object) -> None:
        """Conditional version increment; the first statement of every session write."""
        result = conn.execute(
            update(sessions)
            .where(
                sessions.c.session_id == session_id,
                sessions.c.version == expected_version,
                sessions.c.status == "in_progress",
            )
            .values(version=sessions.c.version + 1, last_activity_at=at, **values)
        )
        if result.rowcount == 1:
            return
        current = conn.execute(select(sessions).where(sessions.c.session_id == session_id)).first()
        if current is None:
            raise SessionNotFoundError(f"session {session_id} does not exist")
        record = _to_session(current)
        if record.status != "in_progress":
            raise SessionClosedError(f"session is {record.status}", extensions={"status": record.status})
        raise ConcurrencyConflictError(
            "the session was changed by another request", extensions={"current_version": record.version}
        )

    def _fetch(self, conn: Connection, session_id: str) -> SessionRecord:
        row = conn.execute(select(sessions).where(sessions.c.session_id == session_id)).first()
        if row is None:
            raise SessionNotFoundError(f"session {session_id} does not exist")
        return _to_session(row)

    def _count_exposure(self, conn: Connection, item_id: str) -> None:
        dialect_insert = postgresql.insert if not self._is_sqlite else sqlite.insert
        stmt = dialect_insert(item_exposure).values(item_id=item_id, count=1)
        conn.execute(stmt.on_conflict_do_update(index_elements=["item_id"], set_={"count": item_exposure.c.count + 1}))

    # ---- port --------------------------------------------------------------------------

    def ping(self) -> None:
        with self._read() as conn:
            conn.execute(text("SELECT 1"))

    def start_attempt(self, new: NewSession) -> SessionRecord:
        for _ in range(START_RETRIES):
            try:
                with self._write() as conn:
                    conn.execute(
                        update(sessions)
                        .where(sessions.c.user_hash == new.user_hash, sessions.c.status == "in_progress")
                        .values(status="abandoned", version=sessions.c.version + 1, completed_at=new.started_at)
                    )
                    latest = conn.execute(
                        select(func.max(sessions.c.attempt_no)).where(sessions.c.user_hash == new.user_hash)
                    ).scalar()
                    attempt = int(latest or 0) + 1
                    conn.execute(
                        sessions.insert().values(
                            session_id=new.session_id,
                            user_hash=new.user_hash,
                            attempt_no=attempt,
                            mode=new.mode,
                            seed=new.seed_for(attempt),
                            test_length=new.test_length,
                            status="in_progress",
                            started_at=new.started_at,
                            last_activity_at=new.started_at,
                            flags_json="[]",
                            resume_token_hash=new.resume_token_hash,
                            listening=new.listening,
                            version=0,
                        )
                    )
                    return self._fetch(conn, new.session_id)
            except IntegrityError:
                continue  # a concurrent start took this attempt number; recompute it
        raise ConcurrencyConflictError("could not allocate an attempt number; please retry")

    def get(self, session_id: str) -> SessionRecord | None:
        with self._read() as conn:
            row = conn.execute(select(sessions).where(sessions.c.session_id == session_id)).first()
        return _to_session(row) if row is not None else None

    def latest_in_progress(self, user_hash: str) -> SessionRecord | None:
        with self._read() as conn:
            row = conn.execute(
                select(sessions)
                .where(sessions.c.user_hash == user_hash, sessions.c.status == "in_progress")
                .order_by(sessions.c.attempt_no.desc())
                .limit(1)
            ).first()
        return _to_session(row) if row is not None else None

    def seen_items(self, user_hash: str, before_attempt: int | None = None) -> dict[str, int]:
        stmt = (
            select(responses.c.item_id, func.max(sessions.c.attempt_no))
            .join(sessions, sessions.c.session_id == responses.c.session_id)
            .where(sessions.c.user_hash == user_hash)
            .group_by(responses.c.item_id)
        )
        if before_attempt is not None:
            stmt = stmt.where(sessions.c.attempt_no < before_attempt)
        with self._read() as conn:
            return {str(item_id): int(attempt) for item_id, attempt in conn.execute(stmt)}

    def answers(self, session_id: str) -> list[AnswerRecord]:
        with self._read() as conn:
            rows = conn.execute(
                select(responses).where(responses.c.session_id == session_id).order_by(responses.c.position)
            ).all()
        return [_to_answer(r) for r in rows]

    def add_answer(
        self, session_id: str, expected_version: int, answer: AnswerRecord, *, routes_from: int | None = None
    ) -> SessionRecord:
        try:
            with self._write() as conn:
                self._bump(conn, session_id, expected_version, answer.answered_at)
                conn.execute(
                    responses.insert().values(
                        session_id=session_id,
                        position=answer.position,
                        item_id=answer.item_id,
                        item_version=answer.item_version,
                        stage=answer.stage,
                        chosen_option=answer.chosen_option,
                        is_correct=int(answer.is_correct),
                        response_time_s=answer.response_time_s,
                        answered_at=answer.answered_at,
                        changes=0,
                        first_response_time_s=(
                            answer.response_time_s
                            if answer.first_response_time_s is None
                            else answer.first_response_time_s
                        ),
                        play_count=answer.play_count,
                    )
                )
                self._count_exposure(conn, answer.item_id)
                if routes_from is not None:
                    conn.execute(
                        update(responses)
                        .where(responses.c.session_id == session_id, responses.c.position >= routes_from)
                        .values(routed_correct=responses.c.is_correct)
                    )
                return self._fetch(conn, session_id)
        except IntegrityError as exc:
            raise ConcurrencyConflictError(f"position {answer.position} was already answered") from exc

    def change_answer(
        self,
        session_id: str,
        expected_version: int,
        *,
        position: int,
        item_id: str,
        chosen_option: str,
        is_correct: bool,
        extra_time_s: float,
        changed_at: datetime,
        play_count: int | None = None,
    ) -> SessionRecord:
        with self._write() as conn:
            self._bump(conn, session_id, expected_version, changed_at)
            result = conn.execute(
                update(responses)
                .where(
                    responses.c.session_id == session_id,
                    responses.c.position == position,
                    responses.c.item_id == item_id,
                )
                .values(
                    chosen_option=chosen_option,
                    is_correct=int(is_correct),
                    response_time_s=responses.c.response_time_s + max(0.0, extra_time_s),
                    answered_at=changed_at,
                    changes=responses.c.changes + 1,
                    play_count=play_count if play_count is not None else responses.c.play_count,
                )
            )
            if result.rowcount != 1:
                # Raising rolls back the version bump made above.
                raise ConcurrencyConflictError(f"no stored answer for {item_id} at position {position}")
            return self._fetch(conn, session_id)

    def touch(self, session_id: str, expected_version: int, *, resume_token_hash: str, at: datetime) -> SessionRecord:
        with self._write() as conn:
            self._bump(conn, session_id, expected_version, at, resume_token_hash=resume_token_hash)
            return self._fetch(conn, session_id)

    def finish(
        self,
        session_id: str,
        expected_version: int,
        *,
        status: SessionStatus,
        result: Result | None,
        flags: Sequence[str],
        engine_state_json: str,
        finished_at: datetime,
    ) -> SessionRecord:
        if status not in ("completed", "abandoned", "timeout"):
            raise ValueError(f"cannot finish a session as {status!r}")
        with self._write() as conn:
            self._bump(
                conn,
                session_id,
                expected_version,
                finished_at,
                status=status,
                completed_at=finished_at,
                theta=result.theta if result else None,
                se=result.se if result else None,
                level=result.level if result else None,
                scaled_score=result.scaled_score if result else None,
                flags_json=json.dumps(list(flags)),
                engine_json=engine_state_json,
            )
            return self._fetch(conn, session_id)

    def expire_idle(self, idle_before: datetime, *, at: datetime) -> int:
        with self._write() as conn:
            result = conn.execute(
                update(sessions)
                .where(sessions.c.status == "in_progress", sessions.c.last_activity_at < idle_before)
                .values(status="timeout", completed_at=at, version=sessions.c.version + 1)
            )
        return int(result.rowcount)

    def list_sessions(self, *, limit: int, offset: int) -> list[SessionRecord]:
        with self._read() as conn:
            rows = conn.execute(
                select(sessions)
                .order_by(sessions.c.started_at.desc(), sessions.c.session_id)
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_session(r) for r in rows]

    def count_sessions(self) -> int:
        with self._read() as conn:
            return int(conn.execute(select(func.count()).select_from(sessions)).scalar() or 0)

    def exposure_counts(self) -> dict[str, int]:
        with self._read() as conn:
            return {str(item_id): int(count) for item_id, count in conn.execute(select(item_exposure))}

    def iter_answers(self) -> Iterator[ExportedAnswer]:
        with self._read() as conn:
            result = conn.execution_options(yield_per=500).execute(
                select(responses).order_by(responses.c.session_id, responses.c.position)
            )
            for row in result:
                yield ExportedAnswer(str(row._mapping["session_id"]), _to_answer(row))

    def create_share(self, share_id: str, session_id: str, *, at: datetime) -> ShareRecord:
        with self._write() as conn:
            conn.execute(shares.insert().values(share_id=share_id, session_id=session_id, created_at=at))
        return ShareRecord(share_id, session_id, at, None)

    def get_share(self, share_id: str) -> ShareRecord | None:
        with self._read() as conn:
            row = conn.execute(select(shares).where(shares.c.share_id == share_id)).first()
        return _to_share(row) if row is not None else None

    def active_share(self, session_id: str) -> ShareRecord | None:
        with self._read() as conn:
            row = conn.execute(
                select(shares)
                .where(shares.c.session_id == session_id, shares.c.revoked_at.is_(None))
                .order_by(shares.c.created_at.desc())
                .limit(1)
            ).first()
        return _to_share(row) if row is not None else None

    def revoke_shares(self, session_id: str, *, at: datetime) -> int:
        with self._write() as conn:
            result = conn.execute(
                update(shares)
                .where(shares.c.session_id == session_id, shares.c.revoked_at.is_(None))
                .values(revoked_at=at)
            )
        return int(result.rowcount)
