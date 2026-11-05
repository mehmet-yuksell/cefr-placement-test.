"""Pseudonymisation and secret handling (framework independent).

Only a keyed hash of the normalised email is ever stored. The key is a random
secret: taken from ``PLACEMENT_SECRET_KEY`` (hex) when set, which is what a
multi-instance deployment must do so every replica maps an email to the same
id, or else created once in a local key file. This is pseudonymisation, not
anonymisation: anyone with both the database and the key could test whether a
given email was used.

Sub-keys for other purposes (token signing) are derived from the master key
with HMAC, so one secret protects everything and leaking a derived key does
not reveal the master key.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from pathlib import Path

from placement.errors import InvalidEmailError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 254
KEY_BYTES = 32


def normalise_email(email: str) -> str:
    """Trim and lower-case an email; raise InvalidEmailError if it is not plausible."""
    normalised = email.strip().lower()
    if len(normalised) > MAX_EMAIL_LENGTH or not _EMAIL_RE.match(normalised):
        raise InvalidEmailError("not a valid email address")
    return normalised


def hash_email(email: str, key: bytes) -> str:
    """Keyed hash (HMAC-SHA256) of the normalised email."""
    return hmac.new(key, normalise_email(email).encode("utf-8"), hashlib.sha256).hexdigest()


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
