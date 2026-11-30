"""Public, revocable shares of a completed result.

A ``share_id`` is 16 random bytes followed by a 12-byte HMAC-SHA256 tag of
those bytes (key derived from ``PLACEMENT_SECRET_KEY``), both base64url
encoded: 38 URL-safe characters. It reveals nothing about the session, cannot
be guessed, and a forged or mistyped id is rejected before any database
lookup. Revocation lives in the database (``shares.revoked_at``).

Verification exposes only what a third party needs to read the result:
level, scaled score, domain bands, completion date and test version, with an
explicit statement that this is an estimate and that identity was not verified.
No user hash, answers, IP address or session id ever leaves this module.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import date

import structlog

from placement.bank import ItemBank
from placement.errors import NotShareableError, ShareNotFoundError
from placement.i18n import level_group, t
from placement.repositories import AbstractSessionRepository, SessionRecord, ShareRecord
from placement.services.ports import Clock
from placement.services.test_service import TestService

ID_BYTES = 16
TAG_BYTES = 12
_SHARE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{38}$")

log = structlog.get_logger(__name__)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def bank_fingerprint(bank: ItemBank) -> str:
    """A short hash of every item id and version: changes whenever the scored content changes."""
    digest = hashlib.sha256("\n".join(f"{i.id}:{i.version}" for i in bank.items).encode()).hexdigest()
    return digest[:8]


@dataclass(frozen=True)
class DomainBand:
    domain: str
    label: str
    level: str | None


@dataclass(frozen=True)
class VerifiedResult:
    level: str
    level_group: str
    scaled_score: int
    domains: tuple[DomainBand, ...]
    completed_on: date
    test_version: str
    notice: str


class ShareService:
    def __init__(
        self,
        sessions: AbstractSessionRepository,
        tests: TestService,
        *,
        signing_key: bytes,
        clock: Clock,
        test_version: str,
    ) -> None:
        if len(signing_key) < 32:
            raise ValueError("the share signing key must be at least 32 bytes")
        self._sessions = sessions
        self._tests = tests
        self._key = signing_key
        self._clock = clock
        self._test_version = test_version

    # ---- ids ---------------------------------------------------------------------------------------------------

    def _tag(self, raw: bytes) -> bytes:
        return hmac.new(self._key, raw, hashlib.sha256).digest()[:TAG_BYTES]

    def new_share_id(self) -> str:
        raw = secrets.token_bytes(ID_BYTES)
        return _b64(raw) + _b64(self._tag(raw))

    def is_authentic(self, share_id: str) -> bool:
        """Constant-time check of the id's signature (no database access)."""
        if not _SHARE_ID_RE.match(share_id):
            return False
        try:
            raw, tag = _unb64(share_id[:22]), _unb64(share_id[22:])
        except ValueError:
            return False
        return len(raw) == ID_BYTES and hmac.compare_digest(tag, self._tag(raw))

    # ---- use cases ---------------------------------------------------------------------------------------------

    def share(self, record: SessionRecord, *, consent: bool) -> ShareRecord:
        """Create (or return the existing) public share of a completed, scored session."""
        if not consent:
            raise NotShareableError("sharing needs the test-taker's explicit consent")
        if record.status != "completed" or record.level is None:
            raise NotShareableError(
                "only a completed test with a result can be shared", extensions={"status": record.status}
            )
        existing = self._sessions.active_share(record.session_id)
        if existing is not None:
            return existing
        share = self._sessions.create_share(self.new_share_id(), record.session_id, at=self._clock.now())
        log.info("result_shared")
        return share

    def revoke(self, record: SessionRecord) -> int:
        count = self._sessions.revoke_shares(record.session_id, at=self._clock.now())
        if count:
            log.info("result_share_revoked", count=count)
        return count

    def active(self, record: SessionRecord) -> ShareRecord | None:
        return self._sessions.active_share(record.session_id)

    def verify(self, share_id: str, *, lang: str) -> VerifiedResult:
        """The public view of a shared result; 404 for forged, unknown or revoked ids alike."""
        if not self.is_authentic(share_id):
            raise ShareNotFoundError("unknown share")
        share = self._sessions.get_share(share_id)
        if share is None or not share.active:
            raise ShareNotFoundError("unknown share")
        record = self._sessions.get(share.session_id)
        if record is None or record.completed_at is None:
            raise ShareNotFoundError("unknown share")
        bundle = self._tests.result(record, lang=lang)
        if bundle.result is None:
            raise ShareNotFoundError("unknown share")
        result = bundle.result
        return VerifiedResult(
            level=result.level,
            level_group=level_group(result.level, lang),
            scaled_score=result.scaled_score,
            domains=tuple(
                DomainBand(domain, t(f"domain_{domain}", lang), score.level)
                for domain, score in result.domain_scores.items()
            ),
            completed_on=record.completed_at.date(),
            test_version=self._test_version,
            notice=t("verify_notice", lang),
        )
