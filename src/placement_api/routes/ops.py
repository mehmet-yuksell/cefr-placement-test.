"""Operational endpoints: liveness, readiness, metrics and public configuration."""

from __future__ import annotations

import structlog
from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

from placement.config import MAX_AUDIO_PLAYS, MIN_ITEMS_FOR_RESULT, TEST_LENGTH, stage_lengths
from placement.i18n import DEFAULT_LANGUAGE
from placement_api.deps import ContainerDep
from placement_api.schemas import HealthResponse, MetaResponse, ReadinessResponse

router = APIRouter(tags=["operations"])
log = structlog.get_logger(__name__)


@router.get("/healthz", response_model=HealthResponse, summary="Liveness: the process is up")
def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/readyz",
    response_model=ReadinessResponse,
    summary="Readiness: database reachable and item bank loaded",
    responses={503: {"model": ReadinessResponse}},
)
def readyz(container: ContainerDep) -> JSONResponse:
    checks: dict[str, str] = {}
    try:
        container.sessions.ping()
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - any failure means "not ready"
        log.warning("readiness_database_failed", error_type=type(exc).__name__)
        checks["database"] = "unreachable"
    bank = container.items.bank
    checks["item_bank"] = f"ok ({len(bank)} items)" if len(bank) > 0 else "empty"
    ready = all(checks[name].startswith("ok") for name in ("database", "item_bank"))
    # Informational only: the limiter falls back to memory, so Redis never makes the API unready.
    checks["rate_limiter"] = container.limiter.backend
    out = ReadinessResponse(status="ready" if ready else "not_ready", checks=checks)
    return JSONResponse(out.model_dump(), status_code=200 if ready else 503)


@router.get("/metrics", include_in_schema=False)
def metrics(container: ContainerDep) -> Response:
    if not container.settings.metrics_enabled:
        return Response(status_code=404)
    return Response(container.telemetry.render(), media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/api/meta", response_model=MetaResponse, tags=["meta"], summary="Public test configuration")
def meta(container: ContainerDep) -> MetaResponse:
    settings = container.settings
    return MetaResponse(
        test_length=TEST_LENGTH,
        stage_sizes=list(stage_lengths(TEST_LENGTH)),
        min_items_for_result=MIN_ITEMS_FOR_RESULT,
        languages=["tr", "en"],
        default_language="tr" if DEFAULT_LANGUAGE == "tr" else "en",
        fixed_mode_available=settings.allow_fixed_mode,
        admin_enabled=container.admin.enabled,
        session_idle_ttl_s=settings.session_idle_ttl_minutes * 60,
        listening_enabled=settings.listening_enabled,
        max_audio_plays=MAX_AUDIO_PLAYS,
        google_client_id=settings.google_client_id,
    )
