"""Secondary ports the application services need besides the repositories."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from placement.models import SessionStatus


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, timezone-aware UTC."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass(frozen=True)
class SeedPolicy:
    """Seeds for new attempts: random by default; ``base + attempt`` when a base is fixed (tests, run-throughs)."""

    base: int | None = None

    def random_seed(self) -> int:
        return secrets.randbelow(2**31)


@dataclass(frozen=True)
class IssuedToken:
    token: str
    token_id: str
    expires_at: datetime


@dataclass(frozen=True)
class TokenClaims:
    subject: str
    token_id: str
    expires_at: datetime


class TokenCodec(Protocol):
    """Signed, expiring bearer tokens bound to an audience."""

    def issue(self, subject: str, *, audience: str, ttl_s: int) -> IssuedToken: ...

    def verify(self, token: str, *, audience: str) -> TokenClaims:
        """Return the claims; raise AuthenticationError if invalid, expired or for another audience."""
        ...


class Telemetry(Protocol):
    """Domain events for metrics (implemented with Prometheus by the API adapter)."""

    def session_started(self, *, mode: str, resumed: bool) -> None: ...

    def answer_recorded(self, *, item_id: str, changed: bool) -> None: ...

    def session_finished(self, *, status: SessionStatus, duration_s: float, theta: float | None) -> None: ...


class NullTelemetry:
    def session_started(self, *, mode: str, resumed: bool) -> None:
        return None

    def answer_recorded(self, *, item_id: str, changed: bool) -> None:
        return None

    def session_finished(self, *, status: SessionStatus, duration_s: float, theta: float | None) -> None:
        return None
