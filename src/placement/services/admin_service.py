"""Use cases of the operator: sign in, list sessions, item exposure, calibration exports.

The admin surface exists only when a password is configured. The database
never holds an email address or other identifier, only keyed hashes, so nothing here can
reveal one.
"""

from __future__ import annotations

import csv
import hmac
import io
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime

import structlog

from placement.errors import AuthenticationError, FeatureDisabledError
from placement.repositories import (
    AbstractItemRepository,
    AbstractSessionRepository,
    SessionRecord,
)
from placement.services.ports import IssuedToken, TokenCodec

ADMIN_AUDIENCE = "placement:admin"
ADMIN_SUBJECT = "admin"
SESSION_COLUMNS = (
    "session_id",
    "user_hash",
    "attempt_no",
    "mode",
    "status",
    "started_at",
    "completed_at",
    "level",
    "scaled_score",
    "theta",
    "se",
    "test_length",
)
RESPONSE_COLUMNS = (
    "session_id",
    "position",
    "item_id",
    "item_version",
    "stage",
    "chosen_option",
    "is_correct",
    "response_time_s",
    "first_response_time_s",
    "changes",
    "answered_at",
)

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ExposureRow:
    item_id: str
    count: int
    rate: float | None


class AdminService:
    def __init__(
        self,
        sessions: AbstractSessionRepository,
        items: AbstractItemRepository,
        tokens: TokenCodec,
        *,
        password: str | None,
        token_ttl_s: int = 3600,
    ) -> None:
        self._sessions = sessions
        self._items = items
        self._tokens = tokens
        self._password = password or None
        self._ttl = token_ttl_s

    @property
    def enabled(self) -> bool:
        return self._password is not None

    def _require_enabled(self) -> str:
        if self._password is None:
            raise FeatureDisabledError("the admin interface is disabled")
        return self._password

    def login(self, password: str) -> IssuedToken:
        expected = self._require_enabled()
        if not hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8")):
            log.warning("admin_login_failed")
            raise AuthenticationError("wrong password")
        log.info("admin_login")
        return self._tokens.issue(ADMIN_SUBJECT, audience=ADMIN_AUDIENCE, ttl_s=self._ttl)

    def authorize(self, token: str) -> None:
        self._require_enabled()
        claims = self._tokens.verify(token, audience=ADMIN_AUDIENCE)
        if claims.subject != ADMIN_SUBJECT:
            raise AuthenticationError("not an admin token")

    def sessions(self, *, limit: int, offset: int) -> tuple[list[SessionRecord], int]:
        return self._sessions.list_sessions(limit=limit, offset=offset), self._sessions.count_sessions()

    def exposure(self) -> list[ExposureRow]:
        """How often each item was shown, most exposed first (unused items included)."""
        counts = self._sessions.exposure_counts()
        n_sessions = self._sessions.count_sessions()
        rows = [(item.id, counts.get(item.id, 0)) for item in self._items.bank.items]
        rows.sort(key=lambda r: (-r[1], r[0]))
        return [ExposureRow(item_id, count, count / n_sessions if n_sessions else None) for item_id, count in rows]

    def sessions_csv(self) -> Iterator[str]:
        """CSV of every session, streamed in pages."""

        def rows() -> Iterator[tuple[object, ...]]:
            offset, page = 0, 500
            while True:
                batch = self._sessions.list_sessions(limit=page, offset=offset)
                for s in batch:
                    yield (
                        s.session_id,
                        s.user_hash,
                        s.attempt_no,
                        s.mode,
                        s.status,
                        _iso(s.started_at),
                        _iso(s.completed_at),
                        s.level,
                        s.scaled_score,
                        s.theta,
                        s.se,
                        s.test_length,
                    )
                if len(batch) < page:
                    return
                offset += page

        return _csv_lines(SESSION_COLUMNS, rows())

    def responses_csv(self) -> Iterator[str]:
        """CSV of every stored answer (for item calibration), streamed."""
        rows = (
            (
                e.session_id,
                a.position,
                a.item_id,
                a.item_version,
                a.stage,
                a.chosen_option,
                int(a.is_correct),
                a.response_time_s,
                a.first_response_time_s,
                a.changes,
                _iso(a.answered_at),
            )
            for e in self._sessions.iter_answers()
            for a in (e.answer,)
        )
        return _csv_lines(RESPONSE_COLUMNS, rows)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _csv_lines(header: tuple[str, ...], rows: Iterable[tuple[object, ...]]) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    yield buffer.getvalue()
    for row in rows:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(["" if v is None else v for v in row])
        yield buffer.getvalue()
