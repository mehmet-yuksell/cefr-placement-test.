"""Test-taker endpoints under ``/api/test``."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse, JSONResponse

from placement.errors import FeatureDisabledError, NotFoundError
from placement.pdf import card_to_pdf
from placement.report import to_markdown
from placement.security import Identity, device_identity
from placement.services import ResultBundle
from placement_api.deps import (
    ContainerDep,
    PathSessionDep,
    SessionDep,
    client_ip,
    etag,
    expected_version,
)
from placement_api.schemas import (
    AnswerRequest,
    FinishRequest,
    Lang,
    QuestionOut,
    ResultResponse,
    SessionOut,
    StartRequest,
    StartResponse,
)

router = APIRouter(prefix="/api/test", tags=["test"])

LangQuery = Annotated[Lang, Query(description="Language of the result card")]
NO_STORE = {"Cache-Control": "no-store"}


def _session_response(out: SessionOut, *, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        out.model_dump(mode="json"), status_code=status_code, headers={"ETag": etag(out.version), **NO_STORE}
    )


@router.post(
    "/start",
    response_model=StartResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new test, or resume the unfinished one",
    responses={
        200: {"description": "Resumed an unfinished test"},
        409: {
            "description": "An unfinished test exists (code resumable-session-exists) and neither resume nor "
            "force_new was requested; the problem says how far it got and whether it can be resumed"
        },
        401: {"description": "The Google credential failed verification (code invalid-credential)"},
        403: {"description": "Resuming is only possible from the browser that started the test, or when signed in"},
        404: {"description": "A Google credential was sent but Google sign-in is not configured"},
        429: {"description": "Too many attempts from this address"},
        503: {"description": "Google's signing keys could not be fetched (code identity-provider-unavailable)"},
    },
)
def start(body: StartRequest, container: ContainerDep, ip: Annotated[str, Depends(client_ip)]) -> JSONResponse:
    container.limiter.check(f"start:{ip}")
    outcome = container.tests.start(
        _identity(body, container),
        mode=body.mode,
        resume=body.resume,
        force_new=body.force_new,
        resume_token=body.resume_token,
    )
    payload = StartResponse(
        token=outcome.token.token,
        token_expires_at=outcome.token.expires_at,
        resumed=outcome.resumed,
        session=SessionOut.from_snapshot(outcome.snapshot),
    )
    return JSONResponse(
        payload.model_dump(mode="json"),
        status_code=200 if outcome.resumed else 201,
        headers={"ETag": etag(payload.session.version), **NO_STORE},
    )


def _identity(body: StartRequest, container: ContainerDep) -> Identity:
    """A verified Google account when a credential is sent, else the browser's random id."""
    if body.google_credential is not None:
        if container.google is None:
            raise FeatureDisabledError("Google sign-in is not configured")
        return container.google.verify(body.google_credential)
    assert body.device_id is not None  # guaranteed by StartRequest
    return device_identity(body.device_id)


@router.get("/session/{session_id}", response_model=SessionOut, summary="Session state and navigation rules")
def get_session(record: PathSessionDep, container: ContainerDep) -> JSONResponse:
    return _session_response(SessionOut.from_snapshot(container.tests.snapshot(record)))


@router.get("/question/{item_id}", response_model=QuestionOut, summary="An item served in this session")
def get_question(item_id: str, record: SessionDep, container: ContainerDep) -> JSONResponse:
    out = QuestionOut.from_view(container.tests.question(record, item_id))
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/answer",
    response_model=SessionOut,
    summary="Answer the current item, or change an answer within the current part",
    responses={
        409: {"description": "Locked or unreached position, stage confirmation required, or a concurrent change"},
        412: {"description": "If-Match does not match the session version"},
    },
)
def answer(
    body: AnswerRequest,
    record: SessionDep,
    container: ContainerDep,
    version: Annotated[int | None, Depends(expected_version)],
) -> JSONResponse:
    snapshot = container.tests.answer(
        record,
        position=body.position,
        item_id=body.item_id,
        option_id=body.option_id,
        response_time_ms=body.response_time_ms,
        confirm_stage_end=body.confirm_stage_end,
        expected_version=version,
        play_count=body.play_count,
    )
    return _session_response(SessionOut.from_snapshot(snapshot))


AUDIO_TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg"}


@router.get(
    "/audio/{item_id}",
    response_class=FileResponse,
    summary="The recording of a served listening item",
    responses={200: {"content": {t: {} for t in AUDIO_TYPES.values()}}, 404: {"description": "No recording"}},
)
def get_audio(item_id: str, record: SessionDep, container: ContainerDep) -> FileResponse:
    path = container.tests.audio_file(record, item_id)
    return FileResponse(
        path,
        media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"},
    )


@router.post("/finish", response_model=SessionOut, summary="Close the test (abandon=true to stop early)")
def finish(body: FinishRequest, record: SessionDep, container: ContainerDep) -> JSONResponse:
    return _session_response(SessionOut.from_snapshot(container.tests.finish(record, abandon=body.abandon)))


def _bundle(record: PathSessionDep, container: ContainerDep, lang: Lang) -> ResultBundle:
    return container.tests.result(record, lang=lang)


@router.get("/result/{session_id}", response_model=ResultResponse, summary="Scored result and result card")
def get_result(record: PathSessionDep, container: ContainerDep, lang: LangQuery = "tr") -> JSONResponse:
    out = ResultResponse.from_bundle(_bundle(record, container, lang), lang, container.shares.active(record))
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


def _card_or_404(bundle: ResultBundle) -> None:
    if bundle.card is None:
        raise NotFoundError(
            "there is no result card: too few answers",
            extensions={"answered": bundle.answered, "min_items": bundle.min_items},
        )


@router.get(
    "/result/{session_id}/pdf",
    response_class=Response,
    summary="Result card as PDF",
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_result_pdf(record: PathSessionDep, container: ContainerDep, lang: LangQuery = "tr") -> Response:
    bundle = _bundle(record, container, lang)
    _card_or_404(bundle)
    assert bundle.card is not None
    return Response(
        card_to_pdf(bundle.card),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="result-card-{lang}.pdf"', **NO_STORE},
    )


@router.get(
    "/result/{session_id}/markdown",
    response_class=Response,
    summary="Result card as Markdown",
    responses={200: {"content": {"text/markdown": {}}}},
)
def get_result_markdown(record: PathSessionDep, container: ContainerDep, lang: LangQuery = "tr") -> Response:
    bundle = _bundle(record, container, lang)
    _card_or_404(bundle)
    assert bundle.card is not None
    return Response(
        to_markdown(bundle.card),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="result-card-{lang}.md"', **NO_STORE},
    )
