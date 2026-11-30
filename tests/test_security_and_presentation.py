"""Pseudonymisation, tokens, item presentation and the admin service (successors of the Streamlit-era tests)."""

from __future__ import annotations

import threading

import pytest

from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.adapters.tokens import JwtTokenCodec
from placement.errors import (
    AuthenticationError,
    FeatureDisabledError,
    InvalidAnswerError,
    InvalidIdentityError,
)
from placement.models import UNSURE
from placement.repositories import BankItemRepository
from placement.security import (
    derive_key,
    device_identity,
    digest,
    digests_match,
    google_identity,
    hash_identity,
    load_or_create_key,
)
from placement.services import AdminService
from placement.services.presentation import (
    UNSURE_OPTION_ID,
    resolve_option,
    shuffled_options,
    stem_parts,
    stored_option_id,
)
from tests.support import KEY


def test_identities_and_keyed_hashing(tmp_path):
    key = load_or_create_key(tmp_path / "k")
    assert load_or_create_key(tmp_path / "k") == key
    browser = device_identity("A" * 22)
    assert hash_identity(browser, key) == hash_identity(device_identity("A" * 22), key)
    assert hash_identity(browser, key) != hash_identity(browser, b"o" * 32)
    assert len(hash_identity(browser, key)) == 64 and "A" * 22 not in hash_identity(browser, key)
    # The kind is hashed too: a Google account id never maps to the same user as an equal browser id.
    assert hash_identity(google_identity("A" * 22), key) != hash_identity(browser, key)
    assert google_identity("1234567890").authenticated and not browser.authenticated
    for bad in ("short", "A" * 21, "A" * 129, "a b" + "c" * 22, "A" * 22 + "\n", "ali@example.com" + "x" * 10):
        with pytest.raises(InvalidIdentityError):
            device_identity(bad)
    for bad in ("", "x" * 256, "ş" * 5, "a\tb"):
        with pytest.raises(InvalidIdentityError):
            google_identity(bad)


def test_concurrent_key_creation_yields_one_key(tmp_path):
    path = tmp_path / "race" / "secret.key"
    keys: list[bytes] = []
    threads = [threading.Thread(target=lambda: keys.append(load_or_create_key(path))) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(set(keys)) == 1 and len(keys[0]) == 32


def test_existing_streamlit_key_file_is_compatible(tmp_path):
    legacy = tmp_path / "secret.key"
    legacy.write_text(KEY.hex(), encoding="ascii")  # the format storage.load_or_create_key wrote
    assert load_or_create_key(legacy) == KEY


def test_derived_keys_are_purpose_bound():
    assert derive_key(KEY, "tokens") != derive_key(KEY, "other") != KEY
    assert digests_match(digest("abc"), "abc") and not digests_match(digest("abc"), "abd")
    assert not digests_match(None, "abc") and not digests_match(digest("abc"), None)


def test_tokens_check_signature_audience_and_expiry():
    codec = JwtTokenCodec(derive_key(KEY, "tokens"))
    issued = codec.issue("s1", audience="placement:test", ttl_s=60)
    claims = codec.verify(issued.token, audience="placement:test")
    assert (claims.subject, claims.token_id) == ("s1", issued.token_id)
    with pytest.raises(AuthenticationError):
        codec.verify(issued.token, audience="placement:admin")
    with pytest.raises(AuthenticationError):
        JwtTokenCodec(b"z" * 32).verify(issued.token, audience="placement:test")
    expired = codec.issue("s1", audience="placement:test", ttl_s=-60)
    with pytest.raises(AuthenticationError, match="expired"):
        codec.verify(expired.token, audience="placement:test")
    tampered = issued.token[:-2] + ("A" if issued.token[-2] != "A" else "B") + issued.token[-1]
    with pytest.raises(AuthenticationError):
        codec.verify(tampered, audience="placement:test")
    with pytest.raises(ValueError):
        JwtTokenCodec(b"short")


def test_stem_parts_mark_segments_and_gaps():
    parts = stem_parts("She [have] been ___ here & there.")
    assert [(p.kind, p.text) for p in parts] == [
        ("text", "She "),
        ("segment", "have"),
        ("text", " been "),
        ("gap", ""),
        ("text", " here & there."),
    ]
    assert stem_parts("") == ()


def test_option_ids_round_trip_and_hide_the_order(real_bank):
    item = real_bank.get("B1-CLZ-001")
    options = shuffled_options(item, seed=7)
    assert sorted(o.text for o in options) == sorted(item.options)
    for o in options:
        assert resolve_option(item, 7, o.id) == o.text
        assert stored_option_id(item, 7, o.text) == o.id
    assert resolve_option(item, 7, UNSURE_OPTION_ID) == UNSURE
    assert stored_option_id(item, 7, UNSURE) == UNSURE_OPTION_ID
    with pytest.raises(InvalidAnswerError):
        resolve_option(item, 8, options[0].id)  # ids are bound to the session seed


def test_admin_exposure_sorts_and_handles_no_sessions(tmp_path, big_bank):
    engine = make_engine(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    upgrade_database(engine)
    admin = AdminService(SqlSessionRepository(engine), BankItemRepository(big_bank), JwtTokenCodec(KEY), password="pw")
    rows = admin.exposure()
    assert len(rows) == len(big_bank) and all(r.count == 0 and r.rate is None for r in rows)
    assert [r.item_id for r in rows] == sorted(r.item_id for r in rows)
    assert next(iter(admin.sessions_csv())).startswith("session_id,user_hash")
    disabled = AdminService(
        SqlSessionRepository(engine), BankItemRepository(big_bank), JwtTokenCodec(KEY), password=None
    )
    with pytest.raises(FeatureDisabledError):
        disabled.login("pw")
