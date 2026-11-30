"""RFC 7807 (``application/problem+json``) error responses.

Every error leaves the API in one shape::

    {"type": "urn:placement:problem:session-expired", "title": "...", "status": 410,
     "detail": "...", "instance": "/api/test/session/…", "code": "session-expired",
     "request_id": "…", ...extensions}

Clients switch on ``code`` (stable) and may show ``title``/``detail`` (English,
for developers). Unexpected exceptions become a generic 500 whose body leaks
nothing; the traceback goes to the log with the request id.
"""

from __future__ import annotations

from collections.abc import Mapping

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from placement.errors import (
    AuthenticationError,
    ConcurrencyConflictError,
    IdentityProviderUnavailableError,
    InvalidAnswerError,
    InvalidIdentityError,
    InvalidStageTransitionError,
    NotFoundError,
    NotShareableError,
    PermissionDeniedError,
    PlacementDomainError,
    PreconditionFailedError,
    RateLimitedError,
    ResumableSessionExistsError,
    SessionClosedError,
    SessionExpiredError,
    SessionUnrecoverableError,
)

PROBLEM_JSON = "application/problem+json"
TYPE_PREFIX = "urn:placement:problem:"

# Most specific class first: the first isinstance match wins.
STATUS_BY_ERROR: tuple[tuple[type[PlacementDomainError], int], ...] = (
    (InvalidIdentityError, 422),
    (InvalidAnswerError, 422),
    (AuthenticationError, 401),
    (PermissionDeniedError, 403),
    (NotFoundError, 404),
    (SessionExpiredError, 410),
    (PreconditionFailedError, 412),
    (ConcurrencyConflictError, 409),
    (ResumableSessionExistsError, 409),
    (SessionUnrecoverableError, 409),
    (SessionClosedError, 409),
    (InvalidStageTransitionError, 409),
    (RateLimitedError, 429),
    (NotShareableError, 409),
    (IdentityProviderUnavailableError, 503),
)

log = structlog.get_logger(__name__)


def status_for(error: PlacementDomainError) -> int:
    return next((status for cls, status in STATUS_BY_ERROR if isinstance(error, cls)), 400)


def problem(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    extensions: Mapping[str, object] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, object] = {
        "type": TYPE_PREFIX + code,
        "title": title,
        "status": status,
        "code": code,
        "instance": request.url.path,
    }
    if detail:
        body["detail"] = detail
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        body["request_id"] = request_id
    body.update(extensions or {})
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=dict(headers or {}))


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, PlacementDomainError)
    status = status_for(exc)
    headers: dict[str, str] = {}
    if status == 401:
        headers["WWW-Authenticate"] = 'Bearer realm="placement"'
    retry_after = exc.extensions.get("retry_after_s")
    if status == 429 and isinstance(retry_after, int):
        headers["Retry-After"] = str(retry_after)
    log.info("request_rejected", code=exc.code, status=status)
    return problem(
        request,
        status=status,
        code=exc.code,
        title=exc.title,
        detail=exc.detail,
        extensions=exc.extensions,
        headers=headers,
    )


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Input values are left out on purpose: they may contain a credential or a browser id.
    errors = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "msg": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    return problem(
        request, status=422, code="validation-error", title="The request is not valid", extensions={"errors": errors}
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = {404: "not-found", 405: "method-not-allowed", 413: "payload-too-large"}.get(exc.status_code, "http-error")
    title = str(exc.detail) if isinstance(exc.detail, str) else "HTTP error"
    return problem(request, status=exc.status_code, code=code, title=title, headers=dict(exc.headers or {}))


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled_error", error_type=type(exc).__name__)
    return problem(request, status=500, code="internal-error", title="Internal server error")


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PlacementDomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
