"""Use cases of a test-taker: start or resume, see the question, answer, finish, read the result.

Statelessness
-------------
Nothing about a test is kept in process memory between requests. Every call
rebuilds the engine state from the stored answers with :func:`engine.replay`
(deterministic given the seed, the user's earlier exposure and the answers;
about 3 ms for a full test), applies the change and writes it with an
optimistic version check. Any replica can therefore serve any request, and a
crash between two requests loses nothing that was acknowledged.

The psychometric logic (item selection, 3PL/EAP scoring, stage boundaries,
cut scores) lives unchanged in :mod:`placement.engine` and
:mod:`placement.scoring`; this module only orchestrates it.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import structlog

from placement import engine
from placement.config import MAX_AUDIO_PLAYS, MIN_ITEMS_FOR_RESULT, TEST_LENGTH
from placement.engine import TestState
from placement.errors import (
    AuthenticationError,
    ConcurrencyConflictError,
    FeatureDisabledError,
    InvalidStageTransitionError,
    ItemNotFoundError,
    PermissionDeniedError,
    PlayLimitExceededError,
    PreconditionFailedError,
    ResumableSessionExistsError,
    SessionClosedError,
    SessionExpiredError,
    SessionNotFoundError,
    SessionUnrecoverableError,
    StageConfirmationRequiredError,
)
from placement.models import Item, Result, SessionMode, SessionStatus
from placement.report import ErrorCard, ResultCard, build_card, top_error_cards
from placement.repositories import (
    AbstractItemRepository,
    AbstractSessionRepository,
    AnswerRecord,
    NewSession,
    SessionRecord,
)
from placement.scoring import (
    EffortSummary,
    InsufficientDataError,
    RapidGuessMode,
    effort_summary,
    is_rapid_guess,
    score_with_effort,
)
from placement.security import Identity, digest, digests_match, hash_identity
from placement.services.ports import (
    Clock,
    IssuedToken,
    SeedPolicy,
    Telemetry,
    TokenCodec,
)
from placement.services.presentation import (
    OptionView,
    PassageView,
    StemPart,
    passage_view,
    resolve_option,
    shuffled_options,
    stem_parts,
    stored_option_id,
)

TEST_AUDIENCE = "placement:test"
MAX_RESPONSE_TIME_S = 3600.0

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class TestSettings:
    __test__ = False  # not a pytest test class

    session_idle_ttl: timedelta = timedelta(hours=2)
    token_ttl: timedelta = timedelta(hours=24)
    allow_fixed_mode: bool = False
    test_length: int = TEST_LENGTH
    rapid_guess_mode: RapidGuessMode = "off"
    # Listening (PLACEMENT_LISTENING_ENABLED): a content quota for new sessions, clips served from audio_dir.
    listening_enabled: bool = False
    audio_dir: Path | None = None


@dataclass(frozen=True)
class ServedPosition:
    position: int
    item_id: str
    stage: int
    answered: bool
    editable: bool


@dataclass(frozen=True)
class SessionSnapshot:
    """A session rebuilt from storage, plus what the test-taker may do next."""

    record: SessionRecord
    state: TestState
    answers: tuple[AnswerRecord, ...]
    current_item_id: str | None
    editable: range
    time_spent_s: float
    idle_expires_at: datetime
    stage_completed: int | None = None

    @property
    def answered(self) -> int:
        return len(self.state.answers)

    @property
    def finished(self) -> bool:
        return self.record.status != "in_progress" or self.state.finished

    @property
    def current_stage(self) -> int:
        return engine.stage_of(self.state, min(self.answered, self.state.length - 1))

    @property
    def served(self) -> tuple[ServedPosition, ...]:
        """Every item shown so far, including the one on screen now."""
        limit = self.answered + (1 if self.current_item_id is not None else 0)
        return tuple(
            ServedPosition(
                position=pos,
                item_id=self.state.selected[pos],
                stage=engine.stage_of(self.state, pos),
                answered=pos < self.answered,
                editable=pos in self.editable,
            )
            for pos in range(limit)
        )


@dataclass(frozen=True)
class StartOutcome:
    snapshot: SessionSnapshot
    token: IssuedToken
    resumed: bool


@dataclass(frozen=True)
class QuestionView:
    item_id: str
    position: int
    stage: int
    type: str
    instruction: str
    stem: tuple[StemPart, ...]
    passage: PassageView | None
    options: tuple[OptionView, ...]
    selected_option_id: str | None
    editable: bool
    is_current: bool
    has_audio: bool = False
    max_plays: int | None = None
    plays_used: int | None = None


@dataclass(frozen=True)
class ResultBundle:
    record: SessionRecord
    result: Result | None
    card: ResultCard | None
    answered: int
    n_correct: int
    time_spent_s: float
    min_items: int = MIN_ITEMS_FOR_RESULT
    missed_item_ids: tuple[str, ...] = field(default_factory=tuple)
    effort: EffortSummary | None = None
    errors: tuple[ErrorCard, ...] = ()


class TestService:
    """Test-taker use cases over the repository and token ports."""

    __test__ = False  # not a pytest test class

    def __init__(
        self,
        sessions: AbstractSessionRepository,
        items: AbstractItemRepository,
        tokens: TokenCodec,
        *,
        hash_key: bytes,
        clock: Clock,
        seeds: SeedPolicy,
        telemetry: Telemetry,
        settings: TestSettings,
    ) -> None:
        self._sessions = sessions
        self._items = items
        self._tokens = tokens
        self._hash_key = hash_key
        self._clock = clock
        self._seeds = seeds
        self._telemetry = telemetry
        self._settings = settings

    # ---- authentication ----------------------------------------------------------------

    def authorize(self, token: str) -> SessionRecord:
        """The session a bearer token grants access to.

        The token must be correctly signed, unexpired, and still the current
        token of its session (resuming rotates it, revoking older copies).
        """
        claims = self._tokens.verify(token, audience=TEST_AUDIENCE)
        record = self._sessions.get(claims.subject)
        if record is None or not digests_match(record.resume_token_hash, claims.token_id):
            raise AuthenticationError("the token is no longer valid for this session")
        structlog.contextvars.bind_contextvars(
            session_id=record.session_id, attempt_no=record.attempt_no, user_hash=record.user_hash[:12]
        )
        return self._expire_if_idle(record)

    # ---- use cases ---------------------------------------------------------------------

    def start(
        self,
        identity: Identity,
        *,
        mode: SessionMode = "adaptive",
        resume: bool = False,
        force_new: bool = False,
        resume_token: str | None = None,
    ) -> StartOutcome:
        """Start a new attempt, or resume the unfinished one.

        An unfinished attempt may be resumed by the browser that began it (it holds the resume token) or, for an
        authenticated identity (Google sign-in), from any device. Raises ResumableSessionExistsError when an
        unfinished attempt exists and the caller asked for neither ``resume`` nor ``force_new``; its extensions say
        how far it got and whether this caller may resume it.
        """
        if mode == "fixed" and not self._settings.allow_fixed_mode:
            raise FeatureDisabledError("the fixed form is disabled")
        user_hash = hash_identity(identity, self._hash_key)
        structlog.contextvars.bind_contextvars(user_hash=user_hash[:12])
        existing = self._sessions.latest_in_progress(user_hash)
        if existing is not None and self._is_idle(existing):
            self._close_as_timeout(existing)
            existing = None

        if resume:
            if existing is None:
                raise SessionNotFoundError("there is no unfinished test for this user")
            if not (identity.authenticated or self._owns(existing, resume_token)):
                raise PermissionDeniedError("this test can only be resumed in the browser that started it")
            snapshot = self._load(existing)
            issued = self._tokens.issue(
                existing.session_id, audience=TEST_AUDIENCE, ttl_s=int(self._settings.token_ttl.total_seconds())
            )
            record = self._sessions.touch(
                existing.session_id, existing.version, resume_token_hash=digest(issued.token_id), at=self._clock.now()
            )
            self._telemetry.session_started(mode=record.mode, resumed=True)
            log.info("session_resumed", answered=snapshot.answered)
            return StartOutcome(self._load(record), issued, resumed=True)

        if existing is not None and not force_new:
            raise ResumableSessionExistsError(
                "an unfinished test exists for this user",
                extensions={
                    "answered": len(self._sessions.answers(existing.session_id)),
                    "length": existing.test_length,
                    "can_resume": identity.authenticated or self._owns(existing, resume_token),
                },
            )

        session_id = uuid.uuid4().hex
        issued = self._tokens.issue(
            session_id, audience=TEST_AUDIENCE, ttl_s=int(self._settings.token_ttl.total_seconds())
        )
        record = self._sessions.start_attempt(
            NewSession(
                session_id=session_id,
                user_hash=user_hash,
                mode=mode,
                seed_base=self._seeds.base,
                random_seed=self._seeds.random_seed(),
                test_length=self._settings.test_length,
                resume_token_hash=digest(issued.token_id),
                started_at=self._clock.now(),
                listening=self._settings.listening_enabled,
            )
        )
        structlog.contextvars.bind_contextvars(session_id=record.session_id, attempt_no=record.attempt_no)
        self._telemetry.session_started(mode=mode, resumed=False)
        log.info("session_started", mode=mode, identity=identity.kind, abandoned_previous=existing is not None)
        return StartOutcome(self._load(record), issued, resumed=False)

    def snapshot(self, record: SessionRecord) -> SessionSnapshot:
        """Current state of the session (finishing it if the engine has nothing left to ask)."""
        snapshot = self._load(record)
        if record.status == "in_progress" and snapshot.state.finished:
            return self._finish(snapshot, abandoned=False)
        return snapshot

    def question(self, record: SessionRecord, item_id: str) -> QuestionView:
        """An item that has been served in this session (never one not yet reached)."""
        snapshot = self._load(record)
        served = {p.item_id: p for p in snapshot.served}
        if item_id not in served:
            raise PermissionDeniedError(f"item {item_id} has not been served in this session")
        pos = served[item_id]
        item = self._items.get(item_id)
        answered = snapshot.answers[pos.position] if pos.answered else None
        seed = record.seed
        has_audio = self._items.audio_path(item) is not None
        return QuestionView(
            item_id=item.id,
            position=pos.position,
            stage=pos.stage,
            type=item.type,
            instruction=item.instruction,
            stem=stem_parts(item.question),
            passage=self._passage_for(item),
            options=shuffled_options(item, seed),
            selected_option_id=stored_option_id(item, seed, answered.chosen_option) if answered else None,
            editable=pos.editable and record.status == "in_progress",
            is_current=pos.item_id == snapshot.current_item_id and record.status == "in_progress",
            has_audio=has_audio,
            max_plays=MAX_AUDIO_PLAYS if has_audio else None,
            plays_used=(answered.play_count or 0) if has_audio and answered else (0 if has_audio else None),
        )

    def _passage_for(self, item: Item) -> PassageView | None:
        """The passage shown with an item. An audio passage's text is its transcript: only the title is sent,
        so the answer cannot be read instead of heard."""
        if item.passage_id is None:
            return None
        passage = self._items.passage(item.passage_id)
        if passage.audio_path is not None:
            return PassageView(passage.id, passage.title, ())
        return passage_view(passage)

    def audio_file(self, record: SessionRecord, item_id: str) -> Path:
        """The clip of an item served in this session, resolved safely inside the audio directory.

        The path comes from the validated bank, never from the request, and is checked again here so a
        bad bank entry cannot expose another file.
        """
        snapshot = self._load(record)
        if item_id not in {p.item_id for p in snapshot.served}:
            raise PermissionDeniedError(f"item {item_id} has not been served in this session")
        relative = self._items.audio_path(self._items.get(item_id))
        audio_dir = self._settings.audio_dir
        if relative is None or audio_dir is None:
            raise ItemNotFoundError(f"item {item_id} has no recording")
        root = audio_dir.resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ItemNotFoundError(f"the recording of item {item_id} is not available")
        return path

    def answer(
        self,
        record: SessionRecord,
        *,
        position: int,
        item_id: str,
        option_id: str,
        response_time_ms: int,
        confirm_stage_end: bool = False,
        expected_version: int | None = None,
        play_count: int | None = None,
    ) -> SessionSnapshot:
        """Answer the current item, or change an answer in the current stage.

        ``play_count`` is how often the item's clip was played (listening only); more than
        MAX_AUDIO_PLAYS is refused, whatever the player allowed.

        Idempotent: repeating a request whose answer is already stored returns
        the current snapshot without writing anything (safe client retries).
        """
        snapshot = self._load(record)
        item = self._items.get(item_id)
        chosen = resolve_option(item, record.seed, option_id)
        plays = self._check_plays(item, play_count)
        frontier = snapshot.answered
        if position < frontier and (snapshot.answers[position].item_id, snapshot.answers[position].chosen_option) == (
            item_id,
            chosen,
        ):
            return snapshot  # duplicate delivery of an already applied request
        if record.status != "in_progress":
            raise SessionClosedError(f"session is {record.status}", extensions={"status": record.status})
        if expected_version is not None and expected_version != record.version:
            raise PreconditionFailedError(
                "the session changed since it was read", extensions={"current_version": record.version}
            )
        seconds = min(max(response_time_ms / 1000, 0.0), MAX_RESPONSE_TIME_S)
        now = self._clock.now()
        structlog.contextvars.bind_contextvars(
            stage=engine.stage_of(snapshot.state, min(position, record.test_length - 1))
        )

        if position == frontier:
            if snapshot.current_item_id != item_id:
                raise InvalidStageTransitionError(f"{item_id} is not the current item")
            ends_stage = (position + 1) in snapshot.state.stage_ends
            stage = engine.stage_of(snapshot.state, position)
            if ends_stage and not confirm_stage_end:
                raise StageConfirmationRequiredError(
                    "answering this item ends the current part and locks its answers",
                    extensions={
                        "stage": stage,
                        "first_position": engine.stage_start(snapshot.state, position),
                        "last_position": position,
                        "ends_test": position + 1 == snapshot.state.length,
                    },
                )
            updated = self._sessions.add_answer(
                record.session_id,
                record.version,
                AnswerRecord(
                    position=position,
                    item_id=item_id,
                    item_version=item.version,
                    stage=stage,
                    chosen_option=chosen,
                    is_correct=item.is_correct(chosen),
                    response_time_s=round(seconds, 2),
                    changes=0,
                    answered_at=now,
                    play_count=plays,
                ),
            )
            self._telemetry.answer_recorded(item_id=item_id, changed=False)
            log.info("answer_recorded", position=position)
            after = self._load(updated)
            completed = stage if ends_stage else None
        elif position < frontier:
            if snapshot.answers[position].item_id != item_id:
                raise InvalidStageTransitionError(f"{item_id} was not served at position {position}")
            if position not in snapshot.editable:
                raise InvalidStageTransitionError(
                    "this answer is locked: its part has ended", extensions={"position": position}
                )
            updated = self._sessions.change_answer(
                record.session_id,
                record.version,
                position=position,
                item_id=item_id,
                chosen_option=chosen,
                is_correct=item.is_correct(chosen),
                extra_time_s=round(seconds, 2),
                changed_at=now,
                play_count=plays,
            )
            self._telemetry.answer_recorded(item_id=item_id, changed=True)
            log.info("answer_changed", position=position)
            after = self._load(updated)
            completed = None
        else:
            raise InvalidStageTransitionError(f"position {position} has not been reached yet")

        if after.state.finished:
            return self._finish(after, abandoned=False)
        return _with_stage(after, completed)

    def finish(self, record: SessionRecord, *, abandon: bool) -> SessionSnapshot:
        """Close the session. Finishing an already closed session is a no-op."""
        snapshot = self._load(record)
        if record.status != "in_progress":
            return snapshot
        if not abandon and not snapshot.state.finished:
            raise InvalidStageTransitionError(
                "the test is not finished yet; pass abandon=true to stop early",
                extensions={"answered": snapshot.answered, "length": record.test_length},
            )
        return self._finish(snapshot, abandoned=abandon)

    def result(self, record: SessionRecord, *, lang: str) -> ResultBundle:
        """Scored result and localised card of a closed session (recomputed from the answers)."""
        if record.status == "in_progress":
            raise InvalidStageTransitionError("the test is still in progress")
        snapshot = self._load(record, allow_unrecoverable=True)
        pairs = [(self._items.get(a.item_id), a.chosen_option) for a in snapshot.answers]
        n_correct = sum(1 for item, chosen in pairs if item.is_correct(chosen))
        result, effort = self._score(snapshot, complete=record.status == "completed")
        card = None
        errors: tuple[ErrorCard, ...] = ()
        if result is not None:
            titles = {p.id: p.title for p in self._items.bank.passages}
            errors = tuple(top_error_cards(result, pairs, lang=lang, passage_titles=titles))
            card = build_card(
                result,
                pairs,
                lang=lang,
                test_length=record.test_length,
                flags=snapshot.state.flags or record.flags,
                passage_titles=titles,
                effort=effort,
            )
        return ResultBundle(
            record=record,
            result=result,
            card=card,
            answered=len(pairs),
            n_correct=n_correct,
            time_spent_s=snapshot.time_spent_s,
            missed_item_ids=tuple(item.id for item, chosen in pairs if not item.is_correct(chosen)),
            effort=effort,
            errors=errors,
        )

    def expire_idle_sessions(self) -> int:
        """Close every session idle for longer than the TTL as ``timeout`` (periodic sweep)."""
        now = self._clock.now()
        count = self._sessions.expire_idle(now - self._settings.session_idle_ttl, at=now)
        for _ in range(count):
            self._telemetry.session_finished(status="timeout", duration_s=0.0, theta=None)
        if count:
            log.info("idle_sessions_expired", count=count)
        return count

    # ---- internals ---------------------------------------------------------------------

    def _owns(self, record: SessionRecord, token: str | None) -> bool:
        if not token:
            return False
        try:
            claims = self._tokens.verify(token, audience=TEST_AUDIENCE)
        except AuthenticationError:
            return False
        return claims.subject == record.session_id and digests_match(record.resume_token_hash, claims.token_id)

    def _is_idle(self, record: SessionRecord) -> bool:
        return (
            record.status == "in_progress"
            and record.last_activity_at < self._clock.now() - self._settings.session_idle_ttl
        )

    def _expire_if_idle(self, record: SessionRecord) -> SessionRecord:
        if not self._is_idle(record):
            return record
        self._close_as_timeout(record)
        raise SessionExpiredError(
            "the test was idle for too long and has been closed",
            extensions={"idle_ttl_s": int(self._settings.session_idle_ttl.total_seconds())},
        )

    def _close_as_timeout(self, record: SessionRecord) -> None:
        try:
            snapshot = self._load(record, allow_unrecoverable=True)
            self._finish(snapshot, abandoned=True, status="timeout")
        except (SessionClosedError, ConcurrencyConflictError):
            pass  # another request changed or closed it first; the next read sees its outcome

    def _load(self, record: SessionRecord, *, allow_unrecoverable: bool = False) -> SessionSnapshot:
        answers = tuple(self._sessions.answers(record.session_id))
        bank = self._items.bank
        state: TestState | None = None
        if all(self._items.contains(a.item_id) for a in answers):
            state = engine.replay(
                bank,
                [(a.item_id, self._items.get(a.item_id).is_correct(a.chosen_option)) for a in answers],
                seed=record.seed,
                mode=record.mode,
                length=record.test_length,
                seen=self._sessions.seen_items(record.user_hash, before_attempt=record.attempt_no),
                listening=record.listening,
            )
        if state is None:
            if not allow_unrecoverable:
                raise SessionUnrecoverableError("the stored answers no longer match the item bank")
            state = _unreplayable_state(record, answers, self._items)
        current: Item | None = None
        if record.status == "in_progress" and not state.finished:
            current = engine.current_item(state, bank)
        editable = engine.editable_range(state) if record.status == "in_progress" else range(0)
        return SessionSnapshot(
            record=record,
            state=state,
            answers=answers,
            current_item_id=current.id if current is not None else None,
            editable=editable,
            time_spent_s=round(sum(a.response_time_s for a in answers), 2),
            idle_expires_at=record.last_activity_at + self._settings.session_idle_ttl,
        )

    def _check_plays(self, item: Item, play_count: int | None) -> int | None:
        has_audio = self._items.audio_path(item) is not None
        if not has_audio:
            if play_count:
                raise PlayLimitExceededError(f"item {item.id} has no recording to play")
            return None
        plays = play_count or 0
        if plays > MAX_AUDIO_PLAYS:
            raise PlayLimitExceededError(
                f"the recording was played {plays} times; at most {MAX_AUDIO_PLAYS} are allowed",
                extensions={"max_plays": MAX_AUDIO_PLAYS, "play_count": plays},
            )
        return plays

    def _rapid_markers(self, snapshot: SessionSnapshot) -> list[bool | None]:
        """Per scored answer: a rapid guess on its first view, not one, or unknown (None)."""
        by_item = {a.item_id: a for a in snapshot.answers}
        markers: list[bool | None] = []
        for item_id in snapshot.state.selected[: len(snapshot.state.answers)]:
            stored = by_item.get(item_id)
            first = stored.first_response_time_s if stored is not None else None
            markers.append(None if first is None else is_rapid_guess(self._items.get(item_id).type, first))
        return markers

    def _score(self, snapshot: SessionSnapshot, *, complete: bool) -> tuple[Result | None, EffortSummary]:
        """Score with the configured effort moderation (``off`` is exactly the plain 3PL/EAP score)."""
        mode = self._settings.rapid_guess_mode
        markers = self._rapid_markers(snapshot)
        responses = engine.scored_responses(snapshot.state, self._items.bank)
        try:
            return score_with_effort(responses, markers, mode=mode, complete=complete)
        except InsufficientDataError:
            return None, effort_summary(markers, mode)

    def _finish(
        self, snapshot: SessionSnapshot, *, abandoned: bool, status: SessionStatus | None = None
    ) -> SessionSnapshot:
        final: SessionStatus = status or ("abandoned" if abandoned else "completed")
        result, effort = self._score(snapshot, complete=final == "completed")
        flags = [*snapshot.state.flags, *(["low_effort"] if effort.low_effort else [])]
        now = self._clock.now()
        record = self._sessions.finish(
            snapshot.record.session_id,
            snapshot.record.version,
            status=final,
            result=result,
            flags=flags,
            engine_state_json=json.dumps(snapshot.state.to_dict()),
            finished_at=now,
        )
        duration = (now - record.started_at).total_seconds()
        self._telemetry.session_finished(
            status=final, duration_s=duration, theta=result.theta if result is not None else None
        )
        log.info("session_finished", status=final, answered=snapshot.answered, level=result.level if result else None)
        return self._load(record, allow_unrecoverable=True)


def _with_stage(snapshot: SessionSnapshot, stage_completed: int | None) -> SessionSnapshot:
    if stage_completed is None:
        return snapshot
    return SessionSnapshot(
        record=snapshot.record,
        state=snapshot.state,
        answers=snapshot.answers,
        current_item_id=snapshot.current_item_id,
        editable=snapshot.editable,
        time_spent_s=snapshot.time_spent_s,
        idle_expires_at=snapshot.idle_expires_at,
        stage_completed=stage_completed,
    )


def _unreplayable_state(
    record: SessionRecord, answers: tuple[AnswerRecord, ...], items: AbstractItemRepository
) -> TestState:
    """A read-only state for a closed session whose items changed (scored from what still exists)."""
    state = engine.new_test(items.bank, seed=record.seed, mode=record.mode, length=record.test_length)
    for a in answers:
        if items.contains(a.item_id):
            state.selected.append(a.item_id)
            state.answers.append(items.get(a.item_id).is_correct(a.chosen_option))
    state.finished = True
    return state
