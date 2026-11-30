"""Signed, expiring bearer tokens (JWT, HS256) for the :class:`TokenCodec` port.

Each token carries a random ``jti``. The server stores only the SHA-256 of
the jti of a session's current token and compares it in constant time, so
tokens can be revoked (resuming rotates them) without a token blocklist, and
a leaked database row cannot be turned back into a token. PyJWT checks the
signature with a constant-time comparison and validates ``exp``, ``iat``,
``nbf`` and ``aud``.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

import jwt

from placement.errors import AuthenticationError
from placement.services.ports import IssuedToken, TokenClaims

ALGORITHM = "HS256"
ISSUER = "placement-api"
LEEWAY_S = 5


class JwtTokenCodec:
    def __init__(self, signing_key: bytes) -> None:
        if len(signing_key) < 32:
            raise ValueError("the signing key must be at least 32 bytes")
        self._key = signing_key

    def issue(self, subject: str, *, audience: str, ttl_s: int) -> IssuedToken:
        # Wall-clock time on purpose: PyJWT validates exp/iat against the real clock.
        now = datetime.now(UTC).replace(microsecond=0)
        expires = now + timedelta(seconds=ttl_s)
        token_id = secrets.token_urlsafe(18)
        token = jwt.encode(
            {
                "sub": subject,
                "aud": audience,
                "iss": ISSUER,
                "jti": token_id,
                "iat": int(now.timestamp()),
                "nbf": int(now.timestamp()),
                "exp": int(expires.timestamp()),
            },
            self._key,
            algorithm=ALGORITHM,
        )
        return IssuedToken(token=token, token_id=token_id, expires_at=expires)

    def verify(self, token: str, *, audience: str) -> TokenClaims:
        try:
            claims = jwt.decode(
                token,
                self._key,
                algorithms=[ALGORITHM],
                audience=audience,
                issuer=ISSUER,
                leeway=LEEWAY_S,
                options={"require": ["sub", "aud", "iss", "jti", "exp", "iat"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("the token has expired") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("the token is not valid") from exc
        return TokenClaims(
            subject=str(claims["sub"]),
            token_id=str(claims["jti"]),
            expires_at=datetime.fromtimestamp(int(claims["exp"]), UTC),
        )
