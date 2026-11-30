"""Request and response models (Pydantic v2).

Requests are strict (no type coercion) and reject unknown fields. Responses
are built from the application layer's dataclasses by the ``from_*``
constructors, never from ORM objects, so the wire format is explicit.
No response ever contains an answer key for an item that is still open.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from placement.config import CEFR_LEVELS, CUT_SCORES, SCALED_THETA_RANGE
from placement.i18n import level_group, t
from placement.models import Result
from placement.report import ErrorCard, ResultCard
from placement.repositories import ShareRecord
from placement.services import QuestionView, ResultBundle, SessionSnapshot
from placement.services.presentation import UNSURE_OPTION_ID
from placement.services.share_service import VerifiedResult

Lang = Literal["tr", "en"]
Mode = Literal["adaptive", "linear", "fixed"]
Status = Literal["in_progress", "completed", "abandoned", "timeout"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class OutModel(BaseModel):
    model_config = ConfigDict(frozen=True)


# ---- requests ------------------------------------------------------------------------------


class StartRequest(StrictModel):
    device_id: str | None = Field(
        default=None,
        min_length=22,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Random id the browser creates once and keeps (at least 128 bits, base64url). Not personal data "
        "the user typed; only its keyed hash is stored.",
    )
    google_credential: str | None = Field(
        default=None,
        min_length=1,
        max_length=4096,
        description="Optional Google Sign-In ID token. When present it identifies the user and device_id is ignored.",
    )
    mode: Mode | None = Field(
        default=None, description="Test form; null uses the server's PLACEMENT_TEST_MODE (fixed needs permission)."
    )
    resume: bool = False
    force_new: bool = False
    resume_token: str | None = Field(default=None, max_length=4096)

    @model_validator(mode="after")
    def _needs_an_identity(self) -> StartRequest:
        if self.device_id is None and self.google_credential is None:
            raise ValueError("either device_id or google_credential is required")
        return self


class AnswerRequest(StrictModel):
    position: int = Field(ge=0, le=500)
    item_id: str = Field(min_length=1, max_length=64)
    option_id: str = Field(min_length=1, max_length=64)
    response_time_ms: int = Field(ge=0, le=86_400_000)
    play_count: int | None = Field(
        default=None, ge=0, le=100, description="Times the item's recording was played (listening items)."
    )


class FinishRequest(StrictModel):
    abandon: bool = False


class AdminLoginRequest(StrictModel):
    password: str = Field(min_length=1, max_length=1024)


# ---- session ---------------------------------------------------------------------------------


class PositionOut(OutModel):
    position: int
    item_id: str
    stage: int
    answered: bool
    editable: bool


class SessionOut(OutModel):
    session_id: str
    attempt_no: int
    mode: Mode
    status: Status
    version: int
    length: int
    stage_sizes: list[int]
    answered: int
    current_position: int | None = Field(description="First unanswered served position (where to continue), or null.")
    current_item_id: str | None
    current_stage: int = Field(
        description="The open part: its questions are all served and may be answered in any order."
    )
    positions: list[PositionOut] = Field(description="Every served position; unserved ones belong to later parts.")
    time_spent_s: float
    started_at: datetime
    idle_expires_at: datetime
    ready_to_finish: bool = Field(description="Every question is answered; finish to see the result.")
    finished: bool
    stage_completed: int | None = Field(
        default=None, description="Set when this request completed a part (and so opened the next one)."
    )

    @classmethod
    def from_snapshot(cls, s: SessionSnapshot) -> SessionOut:
        r = s.record
        return cls(
            session_id=r.session_id,
            attempt_no=r.attempt_no,
            mode=r.mode,
            status=r.status,
            version=r.version,
            length=r.test_length,
            stage_sizes=list(s.state.stage_sizes),
            answered=s.answered,
            current_position=s.current_position,
            current_item_id=s.current_item_id,
            current_stage=s.current_stage,
            positions=[
                PositionOut(
                    position=p.position, item_id=p.item_id, stage=p.stage, answered=p.answered, editable=p.editable
                )
                for p in s.served
            ],
            time_spent_s=s.time_spent_s,
            started_at=r.started_at,
            idle_expires_at=s.idle_expires_at,
            ready_to_finish=s.ready_to_finish,
            finished=s.finished,
            stage_completed=s.stage_completed,
        )


class StartResponse(OutModel):
    token: str
    token_expires_at: datetime
    resumed: bool
    session: SessionOut


# ---- question ----------------------------------------------------------------------------------


class StemPartOut(OutModel):
    kind: Literal["text", "segment", "gap"]
    text: str


class OptionOut(OutModel):
    id: str
    text: str


class PassageOut(OutModel):
    id: str
    title: str
    paragraphs: list[str]


class QuestionOut(OutModel):
    item_id: str
    position: int
    stage: int
    type: str
    instruction: str
    stem: list[StemPartOut]
    passage: PassageOut | None
    options: list[OptionOut]
    unsure_option_id: str = UNSURE_OPTION_ID
    selected_option_id: str | None
    editable: bool
    is_current: bool
    has_audio: bool = Field(description="A recording belongs to this item (GET /api/test/audio/{item_id}).")
    max_plays: int | None
    plays_used: int | None

    @classmethod
    def from_view(cls, q: QuestionView) -> QuestionOut:
        return cls(
            item_id=q.item_id,
            position=q.position,
            stage=q.stage,
            type=q.type,
            instruction=q.instruction,
            stem=[StemPartOut(kind=p.kind, text=p.text) for p in q.stem],
            passage=PassageOut(id=q.passage.id, title=q.passage.title, paragraphs=list(q.passage.paragraphs))
            if q.passage
            else None,
            options=[OptionOut(id=o.id, text=o.text) for o in q.options],
            selected_option_id=q.selected_option_id,
            editable=q.editable,
            is_current=q.is_current,
            has_audio=q.has_audio,
            max_plays=q.max_plays,
            plays_used=q.plays_used,
        )


# ---- result ------------------------------------------------------------------------------------


class DomainScoreOut(OutModel):
    domain: str
    label: str
    n_items: int
    n_correct: int
    percent_correct: float
    theta: float | None
    se: float | None
    level: str | None
    suppressed: bool
    position_pct: float | None = Field(description="Domain theta on the A1-C2 scale (0-100); None when suppressed.")


class ScaleOut(OutModel):
    """Positions on the A1-C2 scale as percentages of its width (theta clipped to the display range)."""

    position_pct: float
    se_low_pct: float
    se_high_pct: float
    cut_scores: list[float]
    levels: list[str]


class ResultOut(OutModel):
    level: str
    level_group: str
    theta: float
    se: float
    scaled_score: int
    level_probabilities: dict[str, float]
    borderline_with: str | None
    complete: bool
    n_answered: int
    domain_scores: list[DomainScoreOut]
    scale: ScaleOut


class MissedItemOut(OutModel):
    item_id: str
    passage_title: str | None
    question: str
    chosen: str
    correct: str
    explanation: str


class CardOut(OutModel):
    lang: Lang
    level: str
    headline: str
    scaled_score: str
    can_do: list[str]
    confidence: list[str]
    subskills: list[str]
    subskill_note: str
    strengths: list[str]
    focus: list[str]
    tags_note: str
    action_plan: list[str]
    missed: list[MissedItemOut]
    notices: list[str]
    disclaimer: str


class EffortOut(OutModel):
    """Rapid-guess summary. ``low_effort`` is only ever true in the "flag" and "exclude" modes."""

    mode: Literal["off", "flag", "exclude"]
    n_responses: int
    n_rapid: int
    n_unknown: int
    share: float
    low_effort: bool


class ResultResponse(OutModel):
    session_id: str
    status: Status
    answered: int
    n_correct: int
    min_items: int
    time_spent_s: float
    has_result: bool
    result: ResultOut | None
    card: CardOut | None
    effort: EffortOut | None
    errors: list[ErrorCardOut]
    share: ShareOut | None

    @classmethod
    def from_bundle(cls, b: ResultBundle, lang: Lang, share: ShareRecord | None = None) -> ResultResponse:
        return cls(
            session_id=b.record.session_id,
            status=b.record.status,
            answered=b.answered,
            n_correct=b.n_correct,
            min_items=b.min_items,
            time_spent_s=b.time_spent_s,
            has_result=b.result is not None,
            result=_result_out(b.result, lang) if b.result else None,
            card=_card_out(b.card) if b.card else None,
            effort=EffortOut(
                mode=b.effort.mode,
                n_responses=b.effort.n_responses,
                n_rapid=b.effort.n_rapid,
                n_unknown=b.effort.n_unknown,
                share=round(b.effort.share, 4),
                low_effort=b.effort.low_effort,
            )
            if b.effort
            else None,
            errors=[ErrorCardOut.from_card(c) for c in b.errors],
            share=ShareOut.from_record(share) if share is not None else None,
        )


def theta_to_percent(theta: float) -> float:
    low, high = SCALED_THETA_RANGE
    return round(100 * (max(low, min(high, theta)) - low) / (high - low), 2)


def _result_out(r: Result, lang: Lang) -> ResultOut:
    return ResultOut(
        level=r.level,
        level_group=level_group(r.level, lang),
        theta=r.theta,
        se=r.se,
        scaled_score=r.scaled_score,
        level_probabilities=dict(r.level_probabilities),
        borderline_with=r.borderline_with,
        complete=r.complete,
        n_answered=r.n_answered,
        domain_scores=[
            DomainScoreOut(
                domain=d.domain,
                label=t(f"domain_{d.domain}", lang),
                n_items=d.n_items,
                n_correct=d.n_correct,
                percent_correct=round(d.percent_correct, 1),
                theta=d.theta,
                se=d.se,
                level=d.level,
                suppressed=d.suppressed,
                position_pct=theta_to_percent(d.theta) if d.theta is not None and not d.suppressed else None,
            )
            for d in r.domain_scores.values()
        ],
        scale=ScaleOut(
            position_pct=theta_to_percent(r.theta),
            se_low_pct=theta_to_percent(r.theta - r.se),
            se_high_pct=theta_to_percent(r.theta + r.se),
            cut_scores=list(CUT_SCORES),
            levels=list(CEFR_LEVELS),
        ),
    )


def _card_out(c: ResultCard) -> CardOut:
    lang: Lang = "en" if c.lang == "en" else "tr"
    return CardOut(
        lang=lang,
        level=c.level,
        headline=c.headline,
        scaled_score=c.scaled_score,
        can_do=list(c.can_do),
        confidence=list(c.confidence),
        subskills=list(c.subskills),
        subskill_note=c.subskill_note,
        strengths=list(c.strengths),
        focus=list(c.focus),
        tags_note=c.tags_note,
        action_plan=list(c.action_plan),
        missed=[
            MissedItemOut(
                item_id=m.item_id,
                passage_title=m.passage_title,
                question=m.question,
                chosen=m.chosen,
                correct=m.correct,
                explanation=m.explanation,
            )
            for m in c.missed
        ],
        notices=list(c.notices),
        disclaimer=c.disclaimer,
    )


# ---- admin and meta ----------------------------------------------------------------------------


class TokenResponse(OutModel):
    token: str
    token_expires_at: datetime


class AdminSessionOut(OutModel):
    session_id: str
    user_hash_prefix: str
    attempt_no: int
    mode: str
    status: Status
    started_at: datetime
    completed_at: datetime | None
    level: str | None
    scaled_score: int | None


class AdminSessionsResponse(OutModel):
    total: int
    limit: int
    offset: int
    sessions: list[AdminSessionOut]


class ExposureOut(OutModel):
    item_id: str
    count: int
    rate: float | None


class MetaResponse(OutModel):
    test_length: int
    stage_sizes: list[int]
    min_items_for_result: int
    languages: list[Lang]
    default_language: Lang
    fixed_mode_available: bool
    admin_enabled: bool
    session_idle_ttl_s: int
    listening_enabled: bool
    max_audio_plays: int
    google_client_id: str | None = Field(description="OAuth client id for the optional Google button; null: off")


class HealthResponse(OutModel):
    status: Literal["ok"]


class ReadinessResponse(OutModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, str]


# ---- error analysis and shares -----------------------------------------------------------------------------------


class MistakeOut(OutModel):
    item_id: str
    passage_title: str | None
    question: str
    chosen: str
    correct: str
    rationale: str | None = Field(description="Why the chosen distractor is wrong (none for 'I'm not sure').")
    explanation: str


class ErrorCardOut(OutModel):
    tag: str
    label: str
    n_items: int
    n_correct: int
    expected_correct: float
    residual: float = Field(description="(observed - expected) correct answers per item; negative = below ability.")
    advice: str
    mistakes: list[MistakeOut]

    @classmethod
    def from_card(cls, c: ErrorCard) -> ErrorCardOut:
        return cls(
            tag=c.tag,
            label=c.label,
            n_items=c.n_items,
            n_correct=c.n_correct,
            expected_correct=c.expected_correct,
            residual=c.residual,
            advice=c.advice,
            mistakes=[
                MistakeOut(
                    item_id=m.item_id,
                    passage_title=m.passage_title,
                    question=m.question,
                    chosen=m.chosen,
                    correct=m.correct,
                    rationale=m.rationale,
                    explanation=m.explanation,
                )
                for m in c.mistakes
            ],
        )


class ShareRequest(StrictModel):
    consent: bool = Field(description="Must be true: the test-taker agrees to publish the result summary.")


class ShareOut(OutModel):
    share_id: str
    created_at: datetime
    verify_path: str

    @classmethod
    def from_record(cls, share: ShareRecord) -> ShareOut:
        return cls(share_id=share.share_id, created_at=share.created_at, verify_path=f"/verify/{share.share_id}")


class VerifyDomainOut(OutModel):
    domain: str
    label: str
    level: str | None = Field(description="None when too few items back the domain band.")


class VerifyOut(OutModel):
    """Everything a shared result reveals (no user hash, answers, IP or session id)."""

    level: str
    level_group: str
    scaled_score: int
    domains: list[VerifyDomainOut]
    completed_on: date
    test_version: str
    notice: str

    @classmethod
    def from_result(cls, v: VerifiedResult) -> VerifyOut:
        return cls(
            level=v.level,
            level_group=v.level_group,
            scaled_score=v.scaled_score,
            domains=[VerifyDomainOut(domain=d.domain, label=d.label, level=d.level) for d in v.domains],
            completed_on=v.completed_on,
            test_version=v.test_version,
            notice=v.notice,
        )
