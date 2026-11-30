"""Verification of Google Sign-In ID tokens.

The browser gets an ID token (a JWT signed by Google) from Google Identity Services and sends it with the start
request. It is checked here with PyJWT against Google's published signing keys: signature (RS256 only), audience
(this deployment's OAuth client id), issuer and expiry. Only the stable account id (``sub``) is used; the email,
name and picture claims in the token are never read or stored.
"""

from __future__ import annotations

from typing import Any, Protocol

import jwt
from jwt import PyJWK, PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError

from placement.errors import IdentityProviderUnavailableError, InvalidCredentialError, InvalidIdentityError
from placement.security import Identity, google_identity

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]


class SigningKeys(Protocol):
    """Where the public key for a token comes from (PyJWKClient in production, a fixed key in tests)."""

    def get_signing_key_from_jwt(self, token: str) -> PyJWK: ...


class GoogleIdTokenVerifier:
    """Turns a Google ID token into an :class:`Identity`, or raises a domain error."""

    def __init__(self, client_id: str, keys: SigningKeys | None = None, *, leeway_s: int = 30) -> None:
        self.client_id = client_id
        # Google rotates its keys every few days; PyJWKClient caches them and refetches for an unknown key id.
        self._keys = keys or PyJWKClient(GOOGLE_CERTS_URL, cache_keys=True, lifespan=3600, timeout=5)
        self._leeway_s = leeway_s

    def verify(self, credential: str) -> Identity:
        try:
            key = self._keys.get_signing_key_from_jwt(credential)
        except PyJWKClientConnectionError as exc:
            raise IdentityProviderUnavailableError("Google's signing keys could not be fetched") from exc
        except jwt.PyJWTError as exc:
            raise InvalidCredentialError("the Google credential is not valid") from exc
        try:
            claims: dict[str, Any] = jwt.decode(
                credential,
                key.key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=GOOGLE_ISSUERS,
                leeway=self._leeway_s,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.PyJWTError as exc:
            raise InvalidCredentialError("the Google credential is not valid") from exc
        subject = claims["sub"]
        if not isinstance(subject, str):
            raise InvalidCredentialError("the Google credential has no account id")
        try:
            return google_identity(subject)
        except InvalidIdentityError as exc:
            raise InvalidCredentialError("the Google credential has no valid account id") from exc
