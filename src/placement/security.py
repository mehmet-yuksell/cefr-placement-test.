"""Pseudonymisation and secret handling (framework independent).

No email, name or other personal detail is ever asked for or stored. A test-taker is identified by an
:class:`Identity`: either a random id the browser creates and keeps, or the stable account id (``sub``) of a
verified Google sign-in. Only a keyed hash of that identity is stored. The key is a random secret: taken from
``PLACEMENT_SECRET_KEY`` (hex) when set, which is what a multi-instance deployment must do so every replica maps an
identity to the same user, or else created once in a local key file. This is pseudonymisation, not anonymisation:
anyone with the database, the key and a given Google account id could test whether that account took the test.

Sub-keys for other purposes (token signing) are derived from the master key
with HMAC, so one secret protects everything and leaking a derived key does
not reveal the master key.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from placement.errors import InvalidIdentityError

# A browser id is at least 128 random bits in base64url (22 characters); the upper bound only limits abuse.
DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{22,128}$")
MAX_SUBJECT_LENGTH = 255
KEY_BYTES = 32

IdentityKind = Literal["device", "google"]


@dataclass(frozen=True)
class Identity:
    """Who is taking the test: a random browser id, or a verified Google account id."""

    kind: IdentityKind
    subject: str

    @property
    def authenticated(self) -> bool:
        """True when an identity provider vouched for the subject (so it may resume on any device)."""
        return self.kind == "google"


def device_identity(device_id: str) -> Identity:
    """The identity of a browser from the random id it keeps; raise InvalidIdentityError if malformed."""
    if not DEVICE_ID_RE.fullmatch(device_id):
        raise InvalidIdentityError("the browser id is not valid")
    return Identity("device", device_id)


def google_identity(subject: str) -> Identity:
    """The identity of a verified Google account (its ``sub`` claim, never the email)."""
    if not subject or len(subject) > MAX_SUBJECT_LENGTH or not subject.isascii() or not subject.isprintable():
        raise InvalidIdentityError("the account id is not valid")
    return Identity("google", subject)


def hash_identity(identity: Identity, key: bytes) -> str:
    """Keyed hash (HMAC-SHA256) of the identity; the kind is part of the input, so kinds never collide."""
    message = f"{identity.kind}:{identity.subject}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def parse_key(hex_key: str) -> bytes:
    """Decode a hex master key and check its length."""
    key = bytes.fromhex(hex_key.strip())
    if len(key) < KEY_BYTES:
        raise ValueError(f"the secret key must be at least {KEY_BYTES} bytes ({2 * KEY_BYTES} hex characters)")
    return key


def load_or_create_key(path: Path) -> bytes:
    """Return the installation's master key from ``path``, creating it on first use.

    The file is created with exclusive mode, so two processes starting at the
    same time cannot both write a different key.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_bytes(KEY_BYTES).hex())
        except FileExistsError:
            pass  # another process won the race; read its key below
    return parse_key(path.read_text(encoding="ascii"))


def derive_key(master: bytes, purpose: str) -> bytes:
    """Purpose-bound sub-key of the master key."""
    return hmac.new(master, f"placement/{purpose}/v1".encode(), hashlib.sha256).digest()


def digest(value: str) -> str:
    """SHA-256 hex digest (for storing token identifiers, never the tokens)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def digests_match(stored: str | None, value: str | None) -> bool:
    """Constant-time check that ``value`` hashes to ``stored``."""
    if not stored or not value:
        return False
    return hmac.compare_digest(stored, digest(value))
