"""Identity without email: random browser ids, and the optional Google sign-in.

Google is replaced by a locally generated RSA key: the verifier gets that key through the same interface
PyJWKClient offers, so signature, audience, issuer and expiry checks run exactly as in production.
"""

from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt import PyJWK
from jwt.algorithms import RSAAlgorithm
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from pydantic import ValidationError

from placement.adapters.google_identity import GoogleIdTokenVerifier
from placement.errors import IdentityProviderUnavailableError, InvalidCredentialError
from placement.security import google_identity, hash_identity
from placement_api.app import create_app
from placement_api.container import build_container
from placement_api.settings import Settings
from tests.support import FakeClock, device_id
from tests.test_api import auth, make_settings, run_to

CLIENT_ID = "1234567890-abcdef.apps.googleusercontent.com"
SUBJECT = "109876543210987654321"


@pytest.fixture(scope="module")
def google_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FixedKeys:
    """Stands in for PyJWKClient: always returns one public key (or raises the given error)."""

    def __init__(self, private_key: rsa.RSAPrivateKey | None = None, error: Exception | None = None) -> None:
        self.error = error
        if private_key is not None:
            jwk: dict[str, Any] = RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
            self.jwk = PyJWK({**jwk, "kid": "k1", "alg": "RS256", "use": "sig"})

    def get_signing_key_from_jwt(self, token: str) -> PyJWK:
        if self.error is not None:
            raise self.error
        jwt.get_unverified_header(token)  # a malformed token fails here, as with PyJWKClient
        return self.jwk


def id_token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": SUBJECT,
        "iat": now,
        "exp": now + 3600,
        "email": "ayse.yilmaz@example.com",
        "name": "Ayşe Yılmaz",
        "picture": "https://example.com/ayse.jpg",
        **overrides,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


# ---- the verifier --------------------------------------------------------------------------


def test_a_valid_google_token_gives_the_account_id_only(google_key):
    verifier = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(google_key))
    identity = verifier.verify(id_token(google_key))
    assert (identity.kind, identity.subject, identity.authenticated) == ("google", SUBJECT, True)
    assert verifier.verify(id_token(google_key, iss="accounts.google.com")).subject == SUBJECT


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "someone-else.apps.googleusercontent.com"},
        {"iss": "https://evil.example.com"},
        {"exp": int(time.time()) - 3600},
        {"sub": None},
        {"sub": 12345},
        {"sub": "x" * 300},
        {"iat": None},
    ],
    ids=["audience", "issuer", "expired", "no-sub", "numeric-sub", "long-sub", "no-iat"],
)
def test_tokens_that_fail_a_claim_check_are_rejected(google_key, overrides):
    verifier = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(google_key))
    with pytest.raises(InvalidCredentialError):
        verifier.verify(id_token(google_key, **overrides))


def test_forged_and_malformed_tokens_are_rejected(google_key):
    verifier = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(google_key))
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.decode(id_token(google_key), options={"verify_signature": False})
    hmac_token = jwt.encode(claims, "a-shared-secret-of-at-least-32-bytes!", algorithm="HS256", headers={"kid": "k1"})
    for token in (id_token(other_key), hmac_token, "not.a.jwt", "garbage"):
        with pytest.raises(InvalidCredentialError):
            verifier.verify(token)


def test_unknown_key_is_invalid_but_an_unreachable_google_is_unavailable(google_key):
    unknown = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(error=PyJWKClientError("no key")))
    with pytest.raises(InvalidCredentialError):
        unknown.verify(id_token(google_key))
    offline = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(error=PyJWKClientConnectionError("down")))
    with pytest.raises(IdentityProviderUnavailableError):
        offline.verify(id_token(google_key))


# ---- settings ------------------------------------------------------------------------------


def test_google_client_id_setting(monkeypatch, tmp_path):
    assert make_settings(tmp_path).google_client_id is None
    assert make_settings(tmp_path, google_client_id="  ").google_client_id is None
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    assert Settings().google_client_id == CLIENT_ID
    with pytest.raises(ValidationError, match="apps.googleusercontent.com"):
        make_settings(tmp_path, google_client_id="my-client-secret")


# ---- the API -------------------------------------------------------------------------------


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def api(tmp_path, clock):
    container = build_container(make_settings(tmp_path / "plain"), clock=clock)
    with TestClient(create_app(container=container)) as client:
        yield client
    container.close()


@pytest.fixture
def google_api(tmp_path, clock, google_key):
    container = build_container(make_settings(tmp_path, google_client_id=CLIENT_ID), clock=clock)
    container.google = GoogleIdTokenVerifier(CLIENT_ID, FixedKeys(google_key))
    with TestClient(create_app(container=container)) as client:
        client.container = container  # type: ignore[attr-defined]
        yield client
    container.close()


def test_meta_announces_google_only_when_configured(api, google_api):
    assert api.get("/api/meta").json()["google_client_id"] is None
    assert google_api.get("/api/meta").json()["google_client_id"] == CLIENT_ID


def test_google_credential_is_rejected_when_google_is_not_configured(api, google_key):
    r = api.post("/api/test/start", json={"google_credential": id_token(google_key)})
    assert r.status_code == 404 and r.json()["code"] == "feature-disabled"


def test_invalid_credential_is_401_and_no_session_is_created(google_api, google_key):
    r = google_api.post("/api/test/start", json={"google_credential": id_token(google_key, aud="x")})
    assert r.status_code == 401 and r.json()["code"] == "invalid-credential"
    assert google_api.container.sessions.count_sessions() == 0


def test_signed_in_users_resume_on_another_device_and_nothing_personal_is_stored(google_api, google_key, tmp_path):
    credential = id_token(google_key)
    first = google_api.post("/api/test/start", json={"google_credential": credential})
    assert first.status_code == 201
    run_to(google_api, first.json()["token"], first.json()["session"], 3)

    # A second device: no resume token, but the same Google account. The browser id it also sends is ignored.
    other_device = {"google_credential": id_token(google_key), "device_id": device_id("phone")}
    pending = google_api.post("/api/test/start", json=other_device)
    assert pending.status_code == 409 and pending.json()["can_resume"] is True
    resumed = google_api.post("/api/test/start", json={**other_device, "resume": True})
    assert resumed.status_code == 200 and resumed.json()["session"]["answered"] == 3
    sid = resumed.json()["session"]["session_id"]
    assert sid == first.json()["session"]["session_id"]
    # Resuming rotated the token: the first device's copy is revoked.
    assert google_api.get(f"/api/test/session/{sid}", headers=auth(first.json()["token"])).status_code == 401

    # The browser id alone is a different user: it neither sees nor can resume the signed-in test.
    anonymous = google_api.post("/api/test/start", json={"device_id": device_id("phone")})
    assert anonymous.status_code == 201 and anonymous.json()["session"]["attempt_no"] == 1

    record = google_api.container.sessions.get(sid)
    assert record is not None and record.user_hash == hash_identity(google_identity(SUBJECT), bytes.fromhex("ab" * 32))
    google_api.container.engine.dispose()
    raw = b"".join(p.read_bytes() for p in tmp_path.glob("api.db*"))
    for secret in (SUBJECT, "ayse", "Ayşe", "example.com", credential[:40]):
        assert secret.encode() not in raw


def test_no_response_sets_a_cookie(api):
    start = api.post("/api/test/start", json={"device_id": device_id("cookie")})
    responses = [
        start,
        api.get("/api/meta"),
        api.get(f"/api/test/session/{start.json()['session']['session_id']}", headers=auth(start.json()["token"])),
        api.post("/api/admin/login", json={"password": "s3cret"}),
    ]
    assert all("set-cookie" not in r.headers for r in responses)
