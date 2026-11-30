"""Result sharing: create and revoke a public link, and verify a shared result."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from placement_api.deps import ContainerDep, PathSessionDep
from placement_api.schemas import Lang, ShareOut, ShareRequest, VerifyOut

router = APIRouter(tags=["sharing"])
NO_STORE = {"Cache-Control": "no-store"}


@router.post(
    "/api/results/{session_id}/share",
    response_model=ShareOut,
    summary="Publish a revocable link to this result (needs consent)",
    responses={409: {"description": "No consent, or the test has no completed result (code not-shareable)"}},
)
def create_share(body: ShareRequest, record: PathSessionDep, container: ContainerDep) -> JSONResponse:
    share = container.shares.share(record, consent=body.consent)
    return JSONResponse(ShareOut.from_record(share).model_dump(mode="json"), status_code=201, headers=NO_STORE)


@router.delete("/api/results/{session_id}/share", status_code=204, summary="Revoke every link to this result")
def revoke_share(record: PathSessionDep, container: ContainerDep) -> Response:
    container.shares.revoke(record)
    return Response(status_code=204, headers=NO_STORE)


@router.get(
    "/api/verify/{share_id}",
    response_model=VerifyOut,
    summary="Public summary of a shared result",
    responses={404: {"description": "Forged, unknown or revoked share id (code share-not-found)"}},
)
def verify(
    share_id: str, container: ContainerDep, lang: Annotated[Lang, Query(description="Language of labels")] = "tr"
) -> JSONResponse:
    out = VerifyOut.from_result(container.shares.verify(share_id, lang=lang))
    # Not cached anywhere: a revoked share must stop working at once.
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
