"""Listening infrastructure behind PLACEMENT_LISTENING_ENABLED (Phase 3)."""

from __future__ import annotations

import copy
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from placement import engine
from placement.bank import load_bank, read_raw_bank, validate_raw
from placement.config import MAX_AUDIO_PLAYS, SLOT_SHARES, TEST_LENGTH, slot_quotas
from placement.errors import ItemNotFoundError
from placement_api.app import create_app
from placement_api.container import ConfigurationError, build_container
from placement_api.settings import Settings
from tests.listening_bank import build_listening_bank
from tests.support import FakeClock, device_id


@pytest.fixture(scope="module")
def listening_dirs(tmp_path_factory):
    return build_listening_bank(tmp_path_factory.mktemp("listening"))


@pytest.fixture(scope="module")
def listening_bank(listening_dirs):
    return load_bank(*listening_dirs)


def issues_for(listening_dirs, mutate) -> list[str]:
    bank_dir, audio_dir = listening_dirs
    raw, issues = read_raw_bank(bank_dir)
    raw = copy.deepcopy(raw)
    mutate(raw)
    return [str(i) for i in issues + validate_raw(raw, audio_dir)]


def item(raw, item_id):
    return next(r for _, r in raw.items if r["id"] == item_id)


# ---- validation -------------------------------------------------------------------------------------------------


def test_listening_bank_is_valid_and_the_real_bank_is_unchanged(listening_bank, real_bank):
    assert sum(i.type == "listening" for i in listening_bank.items) == 24
    assert not any(i.type == "listening" for i in real_bank.items)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda raw: item(raw, "A1-LST-001").pop("audio_path"), "needs its own audio_path or an audio passage"),
        (lambda raw: item(raw, "A1-LST-003").update(audio_path="samples/tone-a.wav"), "not both"),
        (lambda raw: item(raw, "A1-LST-001").update(audio_path="../item_bank/a1.json"), "unsafe audio_path"),
        (lambda raw: item(raw, "A1-LST-001").update(audio_path="samples/missing.wav"), "does not exist"),
        (lambda raw: item(raw, "A1-LST-001").update(audio_path="samples/tone-a.flac"), "must end in one of"),
        (lambda raw: item(raw, "A1-LST-001").update(audio_duration_s=9.0), "differs from the measured"),
        (lambda raw: item(raw, "A1-CLZ-001").update(audio_path="samples/tone-a.wav"), "only listening items"),
        (lambda raw: item(raw, "B1-RDG-001").update(passage_id="P-B1-92"), "needs a text passage"),
        (lambda raw: item(raw, "A1-LST-001").update(domain="reading"), "not allowed for type 'listening'"),
    ],
)
def test_validator_catches_listening_rule_breaks(listening_dirs, mutation, message):
    assert any(message in issue for issue in issues_for(listening_dirs, mutation))


def test_clip_length_limits_and_declared_durations(listening_dirs, tmp_path):
    _bank_dir, audio_dir = listening_dirs
    short = audio_dir / "samples" / "short.wav"
    with wave.open(str(short), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(8000)
        clip.writeframes(b"\x00\x00" * 2000)  # 0.25 s
    (audio_dir / "samples" / "clip.mp3").write_bytes(b"not decoded")
    assert any(
        "must be 1-120 s" in i
        for i in issues_for(listening_dirs, lambda raw: item(raw, "A1-LST-001").update(audio_path="samples/short.wav"))
    )
    assert any(
        "declare audio_duration_s" in i
        for i in issues_for(listening_dirs, lambda raw: item(raw, "A1-LST-001").update(audio_path="samples/clip.mp3"))
    )
    ok = issues_for(
        listening_dirs, lambda raw: item(raw, "A1-LST-001").update(audio_path="samples/clip.mp3", audio_duration_s=12)
    )
    assert ok == []
    short.unlink()
    (audio_dir / "samples" / "clip.mp3").unlink()


# ---- engine -------------------------------------------------------------------------------------------------------


def test_quotas_are_unchanged_without_listening():
    assert slot_quotas(TEST_LENGTH) == slot_quotas(TEST_LENGTH, listening=False)
    assert ("listening", "listening") not in slot_quotas(TEST_LENGTH)
    with_listening = slot_quotas(TEST_LENGTH, listening=True)
    assert sum(with_listening.values()) == TEST_LENGTH and with_listening[("listening", "listening")] == 6
    assert set(SLOT_SHARES) < set(with_listening)


def run(bank, *, listening: bool, seed: int):
    state = engine.new_test(bank, seed=seed, listening=listening)
    while (current := engine.current_item(state, bank)) is not None:
        engine.record_answer(state, bank, current.id, seed % 2 == 0)
    return state


@pytest.mark.parametrize("seed", range(6))
def test_listening_items_are_never_selected_when_disabled(listening_bank, real_bank, seed):
    with_items = run(listening_bank, listening=False, seed=seed)
    without = run(real_bank, listening=False, seed=seed)
    assert with_items.selected == without.selected  # the extra listening units change nothing


@pytest.mark.parametrize("seed", range(6))
def test_listening_quota_is_filled_when_enabled(listening_bank, seed):
    state = run(listening_bank, listening=True, seed=seed)
    kinds = [listening_bank.get(i).type for i in state.selected]
    assert kinds.count("listening") == 6 and len(kinds) == TEST_LENGTH


# ---- API ------------------------------------------------------------------------------------------------------------


def settings_for(tmp_path, dirs, **overrides) -> Settings:
    bank_dir, audio_dir = dirs
    values = {
        "database_url": f"sqlite:///{(tmp_path / 'l.db').as_posix()}",
        "auto_migrate": True,
        "secret_key": "cd" * 32,
        "seed": 3,
        "expiry_sweep_seconds": 0,
        "rate_limit_per_minute": 0,
        "item_bank_dir": bank_dir,
        "audio_dir": audio_dir,
        "listening_enabled": True,
        **overrides,
    }
    return Settings(**values)


def test_enabling_listening_without_listening_items_fails_at_startup(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'x.db').as_posix()}",
        auto_migrate=True,
        secret_key="cd" * 32,
        listening_enabled=True,
    )
    with pytest.raises(ConfigurationError, match="no listening items"):
        build_container(settings)


@pytest.fixture
def api(tmp_path, listening_dirs):
    container = build_container(settings_for(tmp_path, listening_dirs), clock=FakeClock())
    with TestClient(create_app(container=container)) as client:
        client.container = container  # type: ignore[attr-defined]
        yield client
    container.close()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def advance_to_listening(api, token, session):
    """Answer (with the first option) until the current item is a listening item."""
    while True:
        q = api.get(f"/api/test/question/{session['current_item_id']}", headers=auth(token)).json()
        if q["has_audio"]:
            return session, q
        session = api.post(
            "/api/test/answer",
            headers=auth(token),
            json={
                "position": session["answered"],
                "item_id": q["item_id"],
                "option_id": q["options"][0]["id"],
                "response_time_ms": 5000,
                "confirm_stage_end": True,
            },
        ).json()


def test_audio_is_served_and_plays_are_limited_by_the_server(api):
    start = api.post("/api/test/start", json={"device_id": device_id("listen@example.com")}).json()
    token = start["token"]
    assert api.get("/api/meta").json()["listening_enabled"] is True
    session, q = advance_to_listening(api, token, start["session"])
    assert (q["max_plays"], q["plays_used"]) == (MAX_AUDIO_PLAYS, 0) and q["type"] == "listening"

    audio = api.get(f"/api/test/audio/{q['item_id']}", headers=auth(token))
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav"
    assert audio.content[:4] == b"RIFF" and audio.headers["cache-control"] == "private, no-store"
    assert api.get(f"/api/test/audio/{q['item_id']}").status_code == 401

    body = {
        "position": session["answered"],
        "item_id": q["item_id"],
        "option_id": q["options"][1]["id"],
        "response_time_ms": 7000,
        "confirm_stage_end": True,
    }
    refused = api.post("/api/test/answer", headers=auth(token), json={**body, "play_count": MAX_AUDIO_PLAYS + 1})
    assert refused.status_code == 422 and refused.json()["code"] == "play-limit-exceeded"
    assert refused.json()["max_plays"] == MAX_AUDIO_PLAYS
    accepted = api.post("/api/test/answer", headers=auth(token), json={**body, "play_count": MAX_AUDIO_PLAYS})
    assert accepted.status_code == 200
    stored = api.container.sessions.answers(session["session_id"])[session["answered"]]
    assert stored.play_count == MAX_AUDIO_PLAYS
    again = api.get(f"/api/test/question/{q['item_id']}", headers=auth(token)).json()
    assert again["plays_used"] == MAX_AUDIO_PLAYS


def test_audio_of_items_not_yet_served_or_without_audio_is_refused(api, listening_bank):
    start = api.post("/api/test/start", json={"device_id": device_id("peek@example.com")}).json()
    token, session = start["token"], start["session"]
    served = {p["item_id"] for p in session["positions"]}
    unserved = next(i.id for i in listening_bank.items if i.type == "listening" and i.id not in served)
    assert api.get(f"/api/test/audio/{unserved}", headers=auth(token)).status_code == 403
    first = session["current_item_id"]
    if listening_bank.get(first).type != "listening":
        assert api.get(f"/api/test/audio/{first}", headers=auth(token)).status_code == 404
        q = api.get(f"/api/test/question/{first}", headers=auth(token)).json()
        plays = api.post(
            "/api/test/answer",
            headers=auth(token),
            json={
                "position": 0,
                "item_id": first,
                "option_id": q["options"][0]["id"],
                "response_time_ms": 5000,
                "play_count": 1,
            },
        )
        assert plays.status_code == 422 and plays.json()["code"] == "play-limit-exceeded"


def test_a_bad_bank_path_cannot_escape_the_audio_directory(api, monkeypatch):
    start = api.post("/api/test/start", json={"device_id": device_id("escape@example.com")}).json()
    token = start["token"]
    session, q = advance_to_listening(api, token, start["session"])
    monkeypatch.setattr(api.container.items, "audio_path", lambda _item: "../item_bank/a1.json")
    record = api.container.sessions.get(session["session_id"])
    with pytest.raises(ItemNotFoundError):
        api.container.tests.audio_file(record, q["item_id"])
    assert api.get(f"/api/test/audio/{q['item_id']}", headers=auth(token)).status_code == 404


def test_a_session_keeps_its_listening_quota_when_the_setting_changes(tmp_path, listening_dirs):
    on = build_container(settings_for(tmp_path, listening_dirs), clock=FakeClock())
    with TestClient(create_app(container=on)) as client:
        start = client.post("/api/test/start", json={"device_id": device_id("toggle@example.com")}).json()
        session, _ = advance_to_listening(client, start["token"], start["session"])
    on.close()
    assert on.sessions.get(session["session_id"]).listening is True
    off = build_container(settings_for(tmp_path, listening_dirs, listening_enabled=False), clock=FakeClock())
    with TestClient(create_app(container=off)) as client:
        again = client.get(f"/api/test/session/{session['session_id']}", headers=auth(start["token"]))
        assert again.status_code == 200 and again.json()["positions"] == session["positions"]
        fresh = client.post(
            "/api/test/start", json={"device_id": device_id("toggle@example.com"), "force_new": True}
        ).json()
        assert off.sessions.get(fresh["session"]["session_id"]).listening is False
    off.close()


def test_samples_are_tones_of_the_documented_length():
    root = Path(__file__).resolve().parents[1] / "data" / "audio" / "samples"
    for name, seconds in (("tone-a.wav", 2.0), ("tone-b.wav", 3.0)):
        with wave.open(str(root / name), "rb") as clip:
            assert clip.getnframes() / clip.getframerate() == seconds


def test_audio_passage_transcripts_are_never_sent_with_the_question(api, listening_bank):
    start = api.post("/api/test/start", json={"device_id": device_id("transcript@example.com")}).json()
    token, session = start["token"], start["session"]
    while True:
        q = api.get(f"/api/test/question/{session['current_item_id']}", headers=auth(token)).json()
        if q["passage"] is not None and q["has_audio"]:
            break
        session = api.post(
            "/api/test/answer",
            headers=auth(token),
            json={
                "position": session["answered"],
                "item_id": q["item_id"],
                "option_id": q["options"][0]["id"],
                "response_time_ms": 5000,
                "confirm_stage_end": True,
                "play_count": 1 if q["has_audio"] else None,
            },
        ).json()
    passage = listening_bank.passage(q["passage"]["id"])
    assert passage.audio_path is not None and passage.text.startswith("Transcript")
    assert q["passage"]["paragraphs"] == [] and q["passage"]["title"] == passage.title
