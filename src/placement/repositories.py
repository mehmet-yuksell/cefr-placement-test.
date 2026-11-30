"""Persistence ports: what the application layer needs from storage.

The application services depend only on these abstract classes. Adapters
(:mod:`placement.adapters.sql` for SQLite/PostgreSQL, an in-memory fake in
the tests) implement them.

Concurrency contract
--------------------
Every session row carries a ``version`` that each write increments. Writers
pass the version they read (``expected_version``); if another request changed
the session in between, the write changes nothing and raises
:class:`~placement.errors.ConcurrencyConflictError`. This optimistic lock
works the same across threads, processes and replicas because the check and
the increment happen in one conditional ``UPDATE`` inside the write
transaction.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from placement.bank import ItemBank
from placement.errors import ItemNotFoundError
from placement.models import Item, Passage, Result, SessionMode, SessionStatus


@dataclass(frozen=True)
class SessionRecord:
    """One stored test attempt."""

    session_id: str
    user_hash: str
    attempt_no: int
    mode: SessionMode
    seed: int
    test_length: int
    status: SessionStatus
    started_at: datetime
    last_activity_at: datetime
    completed_at: datetime | None
    theta: float | None
    se: float | None
    level: str | None
    scaled_score: int | None
    flags: tuple[str, ...]
    resume_token_hash: str | None
    version: int
    listening: bool = False


@dataclass(frozen=True)
class AnswerRecord:
    """One stored answer (``chosen_option`` is the option text or ``UNSURE``).

    ``response_time_s`` adds up every visit of the item; ``first_response_time_s`` is the time of the first view
    only (None for answers stored before it was recorded and later changed). ``routed_correct`` is the correctness
    the answer had when its part ended and routed the test (None while the part is open).
    """

    position: int
    item_id: str
    item_version: int
    stage: int
    chosen_option: str
    is_correct: bool
    response_time_s: float
    changes: int
    answered_at: datetime
    first_response_time_s: float | None = None
    play_count: int | None = None
    routed_correct: bool | None = None


@dataclass(frozen=True)
class NewSession:
    """Everything needed to open an attempt; the attempt number is assigned by the repository."""

    session_id: str
    user_hash: str
    mode: SessionMode
    seed_base: int | None
    random_seed: int
    test_length: int
    resume_token_hash: str
    started_at: datetime
    listening: bool = False

    def seed_for(self, attempt_no: int) -> int:
        """A fixed base seed gives reproducible attempts (base + attempt); else the random seed."""
        return self.seed_base + attempt_no if self.seed_base is not None else self.random_seed


@dataclass(frozen=True)
class ShareRecord:
    """A public, revocable link to a completed result (``share_id`` is opaque and signed)."""

    share_id: str
    session_id: str
    created_at: datetime
    revoked_at: datetime | None

    @property
    def active(self) -> bool:
        return self.revoked_at is None


@dataclass(frozen=True)
class ExportedAnswer:
    """An answer together with its session id (calibration export)."""

    session_id: str
    answer: AnswerRecord


class AbstractSessionRepository(ABC):
    """Sessions, their answers and item exposure counts."""

    @abstractmethod
    def ping(self) -> None:
        """Raise if the store is unreachable (readiness probe)."""

    @abstractmethod
    def start_attempt(self, new: NewSession) -> SessionRecord:
        """Atomically abandon the user's unfinished attempts and open the next one.

        The attempt number is ``max(attempt_no) + 1`` for the user, computed
        inside the transaction; a unique (user, attempt) constraint resolves
        races between concurrent starts.
        """

    @abstractmethod
    def get(self, session_id: str) -> SessionRecord | None:
        """The session, or None."""

    @abstractmethod
    def latest_in_progress(self, user_hash: str) -> SessionRecord | None:
        """The user's most recent unfinished session, if any."""

    @abstractmethod
    def seen_items(self, user_hash: str, before_attempt: int | None = None) -> dict[str, int]:
        """Item id -> latest attempt number in which the user was shown it.

        With ``before_attempt``, only attempts numbered below it count.
        """

    @abstractmethod
    def answers(self, session_id: str) -> list[AnswerRecord]:
        """The session's answers in position order."""

    @abstractmethod
    def add_answer(
        self, session_id: str, expected_version: int, answer: AnswerRecord, *, routes_from: int | None = None
    ) -> SessionRecord:
        """Store a new answer at ``answer.position`` and count the item's exposure.

        ``routes_from``: this answer completes the open block (an adaptive part, or a whole linear form), which
        starts at that position; in the same transaction every answer from there on records its current
        correctness as ``routed_correct``.
        """

    @abstractmethod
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
        """Change a stored answer in place; exposure is not counted again (``play_count`` if given)."""

    @abstractmethod
    def touch(self, session_id: str, expected_version: int, *, resume_token_hash: str, at: datetime) -> SessionRecord:
        """Rotate the resume token (and mark activity) of an in-progress session."""

    @abstractmethod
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
        """Close an in-progress session as completed, abandoned or timeout."""

    @abstractmethod
    def expire_idle(self, idle_before: datetime, *, at: datetime) -> int:
        """Mark in-progress sessions idle since before ``idle_before`` as ``timeout``; return how many."""

    @abstractmethod
    def list_sessions(self, *, limit: int, offset: int) -> list[SessionRecord]:
        """Sessions, newest first."""

    @abstractmethod
    def count_sessions(self) -> int:
        """Number of stored sessions."""

    @abstractmethod
    def exposure_counts(self) -> dict[str, int]:
        """How many times each item has been shown across all sessions."""

    @abstractmethod
    def iter_answers(self) -> Iterator[ExportedAnswer]:
        """Every stored answer, ordered by session and position (streamed)."""

    @abstractmethod
    def create_share(self, share_id: str, session_id: str, *, at: datetime) -> ShareRecord:
        """Store a new share of a session."""

    @abstractmethod
    def get_share(self, share_id: str) -> ShareRecord | None:
        """The share, active or revoked, or None."""

    @abstractmethod
    def active_share(self, session_id: str) -> ShareRecord | None:
        """The newest unrevoked share of a session, if any."""

    @abstractmethod
    def revoke_shares(self, session_id: str, *, at: datetime) -> int:
        """Revoke every active share of a session; return how many."""


class AbstractItemRepository(ABC):
    """Read access to the validated item bank."""

    @property
    @abstractmethod
    def bank(self) -> ItemBank:
        """The bank object the engine and scoring operate on."""

    def get(self, item_id: str) -> Item:
        """The item; raises ItemNotFoundError."""
        try:
            return self.bank.get(item_id)
        except KeyError as exc:
            raise ItemNotFoundError(f"unknown item {item_id!r}") from exc

    def passage(self, passage_id: str) -> Passage:
        """The passage; raises ItemNotFoundError."""
        try:
            return self.bank.passage(passage_id)
        except KeyError as exc:
            raise ItemNotFoundError(f"unknown passage {passage_id!r}") from exc

    def audio_path(self, item: Item) -> str | None:
        """The clip of a listening item: its own, or its audio passage's (relative to the audio directory)."""
        if item.audio_path is not None:
            return item.audio_path
        if item.passage_id is not None:
            return self.passage(item.passage_id).audio_path
        return None

    def has_listening(self) -> bool:
        """Whether the bank has at least one active listening item."""
        return any(item.type == "listening" and item.status != "retired" for item in self.bank.items)

    def contains(self, item_id: str) -> bool:
        """Whether the bank (still) has this item."""
        return any(item.id == item_id for item in self.bank.items)


class BankItemRepository(AbstractItemRepository):
    """Item repository over an already loaded :class:`ItemBank` (JSON files by default)."""

    def __init__(self, bank: ItemBank) -> None:
        self._bank = bank
        self._ids = frozenset(item.id for item in bank.items)

    @property
    def bank(self) -> ItemBank:
        return self._bank

    def contains(self, item_id: str) -> bool:
        return item_id in self._ids
