"""FastAPI dependencies: the container, bearer authentication and client identity."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from placement.errors import (
    AuthenticationError,
    PermissionDeniedError,
    PreconditionFailedError,
)
from placement.repositories import SessionRecord
from placement_api.container import Container

bearer = HTTPBearer(auto_error=False, description="Session token from POST /api/test/start")
admin_bearer = HTTPBearer(auto_error=False, scheme_name="AdminBearer", description="Token from POST /api/admin/login")


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def _token(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AuthenticationError("a bearer token is required")
    return credentials.credentials


def current_session(
    container: ContainerDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> SessionRecord:
    return container.tests.authorize(_token(credentials))


SessionDep = Annotated[SessionRecord, Depends(current_session)]


def session_in_path(session_id: str, record: SessionDep) -> SessionRecord:
    """The authorised session, which must be the one named in the path."""
    if session_id != record.session_id:
        raise PermissionDeniedError("the token does not grant access to this session")
    return record


PathSessionDep = Annotated[SessionRecord, Depends(session_in_path)]


def require_admin(
    container: ContainerDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(admin_bearer)],
) -> None:
    container.admin.authorize(_token(credentials))


def expected_version(if_match: Annotated[str | None, Header()] = None) -> int | None:
    """Parse an ``If-Match: W/"<version>"`` (or ``"<version>"``) header."""
    if if_match is None or if_match.strip() == "*":
        return None
    raw = if_match.strip().removeprefix("W/").strip('"')
    if not raw.isdigit():
        raise PreconditionFailedError("If-Match must be the session ETag")
    return int(raw)


def client_ip(request: Request, container: ContainerDep) -> str:
    """The client address as seen by the outermost trusted proxy.

    Entries left of the trusted hops can be forged by the client, so the
    address is read from the right: with ``proxy_hops = n`` it is the n-th
    X-Forwarded-For entry from the end.
    """
    hops = container.settings.proxy_hops
    if hops:
        entries = [e.strip() for e in request.headers.get("x-forwarded-for", "").split(",") if e.strip()]
        if len(entries) >= hops:
            return entries[-hops]
    return request.client.host if request.client else "unknown"


def etag(version: int) -> str:
    return f'W/"{version}"'
