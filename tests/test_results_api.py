"""Result API: top-3 error analysis and revocable, signed result shares (Phase 4)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from placement.config import TAG_MIN_ITEMS, TEST_LENGTH
from placement.models import UNSURE, TagScore
from placement.report import top_error_cards
from placement.scoring import ScoredResponse, score_responses
from placement.services.share_service import ShareService
from placement_api.app import create_app
from placement_api.container import build_container
from tests.support import FakeClock
from tests.test_api import auth, make_settings, run_to, start

VERIFY_FIELDS = {"level", "level_group", "scaled_score", "domains", "completed_on", "test_version", "notice"}


# ---- error cards ---------------------------------------------------------------------------------------------------


def scored(answers):
    return [
        ScoredResponse(
            b=item.difficulty_b,
            correct=item.is_correct(chosen),
            a=item.discrimination_a,
            c=item.guessing_c,
            domain=item.domain,
            tag=item.skill_tested,
        )
        for item, chosen in answers
    ]


def test_error_cards_rank_by_residual_not_raw_wrong_count(real_bank):
    items = [i for i in real_bank.items if i.passage_id is None][:40]
    # Every third answer picks the first distractor.
    answers = [(item, item.correct_answer if n % 3 else item.distractors[0]) for n, item in enumerate(items)]
    result = score_responses(scored(answers), complete=True)
    cards = top_error_cards(result, answers, lang="en")
    assert 1 <= len(cards) <= 3
    residuals = [c.residual for c in cards]
    assert residuals == sorted(residuals) and all(r < 0 for r in residuals)
    by_tag = {t.tag: t for t in result.tag_scores}
    for card in cards:
        assert by_tag[card.tag].n_items >= TAG_MIN_ITEMS
        for m in card.mistakes:
            item = real_bank.get(m.item_id)
            assert item.skill_tested == card.tag
            assert m.rationale == item.distractor_rationale[m.chosen]  # why the chosen distractor is wrong


def test_error_cards_respect_the_minimum_items_and_skip_unsure_rationales(real_bank):
    item = next(i for i in real_bank.items if i.passage_id is None)
    result = score_responses([ScoredResponse(b=0.0, correct=bool(n % 2)) for n in range(12)], complete=True)
    thin = replace(result, tag_scores=[TagScore(item.skill_tested, 1, 0, 0.9)])
    assert top_error_cards(thin, [(item, UNSURE)], lang="tr") == []  # 1 item < TAG_MIN_ITEMS: no card
    enough = replace(result, tag_scores=[TagScore(item.skill_tested, 2, 0, 1.6)])
    (card,) = top_error_cards(enough, [(item, UNSURE)], lang="tr")
    assert card.mistakes[0].rationale is None and card.mistakes[0].chosen == "Emin değilim"


# ---- shares --------------------------------------------------------------------------------------------------------


@pytest.fixture
def api(tmp_path):
    container = build_container(make_settings(tmp_path), clock=FakeClock())
    with TestClient(create_app(container=container)) as client:
        client.container = container  # type: ignore[attr-defined]
        yield client
    container.close()


def finished(api, email="share@example.com"):
    s = start(api, email)
    session = run_to(api, s["token"], s["session"], TEST_LENGTH)
    return s["token"], session["session_id"]


def test_result_contains_error_cards_and_no_share_by_default(api):
    token, sid = finished(api)
    result = api.get(f"/api/test/result/{sid}?lang=en", headers=auth(token)).json()
    assert result["share"] is None
    assert len(result["errors"]) <= 3
    for card in result["errors"]:
        assert card["residual"] < 0 and card["n_items"] >= TAG_MIN_ITEMS and card["mistakes"]


def test_share_needs_consent_and_a_completed_result(api):
    token, sid = finished(api)
    refused = api.post(f"/api/results/{sid}/share", json={"consent": False}, headers=auth(token))
    assert refused.status_code == 409 and refused.json()["code"] == "not-shareable"
    s = start(api, "early@example.com")
    run_to(api, s["token"], s["session"], 12)
    closed = api.post("/api/test/finish", json={"abandon": True}, headers=auth(s["token"])).json()
    partial = api.post(f"/api/results/{closed['session_id']}/share", json={"consent": True}, headers=auth(s["token"]))
    assert partial.status_code == 409
    assert api.post(f"/api/results/{sid}/share", json={"consent": True}).status_code == 401


def test_share_verify_and_revoke(api):
    token, sid = finished(api)
    created = api.post(f"/api/results/{sid}/share", json={"consent": True}, headers=auth(token))
    assert created.status_code == 201
    share = created.json()
    share_id = share["share_id"]
    assert len(share_id) == 38 and sid not in share_id and share["verify_path"] == f"/verify/{share_id}"
    again = api.post(f"/api/results/{sid}/share", json={"consent": True}, headers=auth(token)).json()
    assert again["share_id"] == share_id  # one active share per result
    result = api.get(f"/api/test/result/{sid}", headers=auth(token)).json()
    assert result["share"]["share_id"] == share_id

    verified = api.get(f"/api/verify/{share_id}?lang=tr")
    assert verified.status_code == 200 and verified.headers["cache-control"] == "no-store"
    body = verified.json()
    assert set(body) == VERIFY_FIELDS
    assert body["level"] == result["result"]["level"] and body["scaled_score"] == result["result"]["scaled_score"]
    assert {d["domain"] for d in body["domains"]} == {"grammar", "vocabulary", "reading"}
    assert set(body["domains"][0]) == {"domain", "label", "level"}
    assert "resmî sertifika değildir" in body["notice"] and "kimlik doğrulaması yapılmamıştır" in body["notice"]
    english = api.get(f"/api/verify/{share_id}?lang=en").json()
    assert "not an official certificate" in english["notice"] and "identity has not been verified" in english["notice"]
    text = verified.text.lower()
    stored = api.container.sessions.get(sid)
    assert stored.user_hash[:12] not in text and sid not in text and "chosen" not in text

    assert api.delete(f"/api/results/{sid}/share", headers=auth(token)).status_code == 204
    gone = api.get(f"/api/verify/{share_id}")
    assert gone.status_code == 404 and gone.json()["code"] == "share-not-found"
    assert api.get(f"/api/test/result/{sid}", headers=auth(token)).json()["share"] is None
    fresh = api.post(f"/api/results/{sid}/share", json={"consent": True}, headers=auth(token)).json()
    assert fresh["share_id"] != share_id and api.get(f"/api/verify/{fresh['share_id']}").status_code == 200


def test_forged_and_mangled_share_ids_are_rejected_without_a_lookup(api, monkeypatch):
    token, sid = finished(api)
    share_id = api.post(f"/api/results/{sid}/share", json={"consent": True}, headers=auth(token)).json()["share_id"]
    shares: ShareService = api.container.shares
    lookups: list[str] = []
    original = api.container.sessions.get_share
    monkeypatch.setattr(api.container.sessions, "get_share", lambda i: lookups.append(i) or original(i))
    other_key = ShareService(
        api.container.sessions, api.container.tests, signing_key=b"k" * 32, clock=FakeClock(), test_version="x"
    )
    forged = [
        other_key.new_share_id(),  # valid shape, wrong key
        share_id[:22] + ("A" * 16 if share_id[22:] != "A" * 16 else "B" * 16),  # tampered tag
        share_id[:-1],  # wrong length
        "../" + share_id[3:],
        sid,  # a session id is not a share id
    ]
    for fake in forged:
        assert not shares.is_authentic(fake)
        response = api.get(f"/api/verify/{fake}")
        assert response.status_code == 404 and response.json()["code"] in {"share-not-found", "not-found"}
    assert lookups == []
    assert shares.is_authentic(share_id)


def test_other_sessions_cannot_share_or_revoke_a_result(api):
    _token, sid = finished(api)
    other = start(api, "other@example.com")
    assert (
        api.post(f"/api/results/{sid}/share", json={"consent": True}, headers=auth(other["token"])).status_code == 403
    )
    assert api.delete(f"/api/results/{sid}/share", headers=auth(other["token"])).status_code == 403
