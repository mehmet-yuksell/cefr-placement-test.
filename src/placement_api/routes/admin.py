"""Operator endpoints under ``/api/admin`` (404 unless an admin password is configured)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

from placement.errors import FeatureDisabledError
from placement_api.deps import ContainerDep, client_ip, require_admin
from placement_api.schemas import (
    AdminLoginRequest,
    AdminSessionOut,
    AdminSessionsResponse,
    ExposureOut,
    TokenResponse,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
HASH_PREFIX = 10
NO_STORE = {"Cache-Control": "no-store"}


@router.post("/login", response_model=TokenResponse, summary="Exchange the admin password for a short-lived token")
def login(body: AdminLoginRequest, container: ContainerDep, ip: Annotated[str, Depends(client_ip)]) -> JSONResponse:
    if not container.admin.enabled:
        raise FeatureDisabledError("the admin interface is disabled")
    container.limiter.check(f"admin:{ip}")
    issued = container.admin.login(body.password)
    out = TokenResponse(token=issued.token, token_expires_at=issued.expires_at)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.get("/sessions", response_model=AdminSessionsResponse, dependencies=[Depends(require_admin)])
def sessions(
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JSONResponse:
    records, total = container.admin.sessions(limit=limit, offset=offset)
    out = AdminSessionsResponse(
        total=total,
        limit=limit,
        offset=offset,
        sessions=[
            AdminSessionOut(
                session_id=r.session_id,
                user_hash_prefix=r.user_hash[:HASH_PREFIX],
                attempt_no=r.attempt_no,
                mode=r.mode,
                status=r.status,
                started_at=r.started_at,
                completed_at=r.completed_at,
                level=r.level,
                scaled_score=r.scaled_score,
            )
            for r in records
        ],
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.get("/exposure", response_model=list[ExposureOut], dependencies=[Depends(require_admin)])
def exposure(container: ContainerDep) -> JSONResponse:
    rows = [ExposureOut(item_id=r.item_id, count=r.count, rate=r.rate).model_dump() for r in container.admin.exposure()]
    return JSONResponse(rows, headers=NO_STORE)


def _csv(lines: Iterator[str], filename: str) -> StreamingResponse:
    return StreamingResponse(
        lines,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', **NO_STORE},
    )


@router.get("/export/sessions.csv", dependencies=[Depends(require_admin)], response_class=StreamingResponse)
def export_sessions(container: ContainerDep) -> StreamingResponse:
    return _csv(container.admin.sessions_csv(), "sessions.csv")


@router.get("/export/responses.csv", dependencies=[Depends(require_admin)], response_class=StreamingResponse)
def export_responses(container: ContainerDep) -> StreamingResponse:
    return _csv(container.admin.responses_csv(), "responses.csv")
