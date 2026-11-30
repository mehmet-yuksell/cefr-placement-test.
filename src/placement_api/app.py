"""FastAPI application factory.

``create_app()`` wires configuration, the composition root, middleware,
error handlers and routes. Run it with ``placement-api serve`` (or
``uvicorn placement_api.app:create_app --factory``).
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.routing import Match

from placement_api.container import Container, build_container
from placement_api.logs import configure_logging
from placement_api.problems import install_problem_handlers, problem
from placement_api.routes import admin, ops, results, test
from placement_api.settings import Settings

MAX_BODY_BYTES = 64 * 1024
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,128}$")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
}

log = structlog.get_logger("placement_api.access")


def _route_template(request: Request) -> str:
    """The matched route's path template (bounded label cardinality), or ``unmatched``."""
    matched = request.scope.get("route")
    if matched is not None:
        return str(getattr(matched, "path", "unmatched"))
    for route in request.app.router.routes:
        match, _ = route.matches(request.scope)
        if match == Match.FULL:
            return str(getattr(route, "path", "unmatched"))
    return "unmatched"


async def _sweep_idle_sessions(container: Container, every_s: int) -> None:
    while True:
        await asyncio.sleep(every_s)
        try:
            await run_in_threadpool(container.tests.expire_idle_sessions)
        except Exception:  # noqa: BLE001 - the sweep must survive a transient database error
            structlog.get_logger(__name__).exception("idle_sweep_failed")


def create_app(settings: Settings | None = None, *, container: Container | None = None) -> FastAPI:
    settings = settings or (container.settings if container else Settings())
    configure_logging(level=settings.log_level, json=settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        built = container or build_container(settings)
        app.state.container = built
        sweeper = (
            asyncio.create_task(_sweep_idle_sessions(built, settings.expiry_sweep_seconds))
            if settings.expiry_sweep_seconds > 0
            else None
        )
        structlog.get_logger(__name__).info(
            "api_started",
            environment=settings.environment,
            database=built.engine.dialect.name,
            items=len(built.items.bank),
        )
        try:
            yield
        finally:
            if sweeper is not None:
                sweeper.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sweeper
            if container is None:
                built.close()

    app = FastAPI(
        title="Placement Test API",
        version="0.2.0",
        summary="CEFR-aligned adaptive English placement test",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    if container is not None:
        app.state.container = container  # usable before the lifespan runs (tests)
    install_problem_handlers(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
            response: Response = problem(
                request, status=413, code="payload-too-large", title="The request body is too large"
            )
        else:
            response = await call_next(request)
        elapsed = time.perf_counter() - started
        route = _route_template(request)
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        built: Container | None = getattr(request.app.state, "container", None)
        if built is not None and route != "/metrics":
            built.telemetry.observe_request(
                method=request.method, route=route, status=response.status_code, seconds=elapsed
            )
        if route not in ("/healthz", "/readyz", "/metrics"):
            log.info(
                "request",
                method=request.method,
                route=route,
                status=response.status_code,
                duration_ms=round(elapsed * 1000, 1),
            )
        structlog.contextvars.clear_contextvars()
        return response

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type", "If-Match", "X-Request-ID"],
            expose_headers=["ETag", "X-Request-ID", "Retry-After"],
            max_age=600,
        )

    app.include_router(ops.router)
    app.include_router(test.router)
    app.include_router(admin.router)
    app.include_router(results.router)
    return app
