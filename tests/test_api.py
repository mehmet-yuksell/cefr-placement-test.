"""HTTP API integration tests (FastAPI TestClient, SQLite file database, real bank)."""

from __future__ import annotations

import json
import threading

import pytest
from fastapi.testclient import TestClient

from placement.config import MIN_ITEMS_FOR_RESULT, TEST_LENGTH
from placement_api.app import create_app
from placement_api.container import build_container
from placement_api.logs import configure_logging
from placement_api.settings import Settings
from tests.support import FakeClock, device_id

USER = "ali"
PROBLEM = "application/problem+json"


def make_settings(tmp_path, **overrides) -> Settings:
    values = {
        "database_url": f"sqlite:///{(tmp_path / 'api.db').as_posix()}",
        "auto_migrate": True,
        "secret_key": "ab" * 32,
        "seed": 42,
        "admin_password": "s3cret",
        "log_json": True,
        "expiry_sweep_seconds": 0,
        "rate_limit_per_minute": 1000,
        **overrides,
    }
    return Settings(**values)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def api(tmp_path, clock):
    container = build_container(make_settings(tmp_path), clock=clock)
    with TestClient(create_app(container=container)) as client:
        client.container = container  # type: ignore[attr-defined]
        yield client
    container.close()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def start(api, user: str = USER, **body) -> dict:
    r = api.post("/api/test/start", json={"device_id": device_id(user), **body})
    assert r.status_code in (200, 201), r.text
    return r.json()


def key_option(api, token: str, item_id: str, *, correct: bool) -> str:
    q = api.get(f"/api/test/question/{item_id}", headers=auth(token)).json()
    key = api.container.items.get(item_id).correct_answer
    return next(o["id"] for o in q["options"] if (o["text"] == key) == correct)


def answer(api, token, session, *, correct=True, position=None, item_id=None, option_id=None):
    position = session["current_position"] if position is None else position
    item_id = item_id or session["positions"][position]["item_id"]
    body = {
        "position": position,
        "item_id": item_id,
        "option_id": option_id or key_option(api, token, item_id, correct=correct),
        "response_time_ms": 4000,
    }
    return api.post("/api/test/answer", json=body, headers=auth(token))


def run_to(api, token, session, n):
    """Answer in order up to ``n`` answers; at the full length, also finish the test."""
    while session["answered"] < n and session["current_position"] is not None:
        r = answer(api, token, session, correct=session["answered"] % 3 != 0)
        assert r.status_code == 200, r.text
        session = r.json()
    if session["ready_to_finish"] and n >= TEST_LENGTH:
        r = api.post("/api/test/finish", json={"abandon": False}, headers=auth(token))
        assert r.status_code == 200, r.text
        session = r.json()
    return session


# ---- operations --------------------------------------------------------------------------


def test_health_readiness_meta_and_openapi(api):
    assert api.get("/healthz").json() == {"status": "ok"}
    ready = api.get("/readyz").json()
    assert ready["status"] == "ready" and ready["checks"]["item_bank"].startswith("ok")
    meta = api.get("/api/meta").json()
    assert meta["test_length"] == TEST_LENGTH and meta["stage_sizes"] == [10, 10, 8]
    assert meta["admin_enabled"] is True and meta["fixed_mode_available"] is False
    spec = api.get("/api/openapi.json").json()
    assert {"/api/test/start", "/api/test/answer", "/api/test/result/{session_id}/pdf"} <= set(spec["paths"])


def test_readiness_reports_an_unreachable_database(api, monkeypatch):
    def boom() -> None:
        raise RuntimeError("down")

    monkeypatch.setattr(api.container.sessions, "ping", boom)
    r = api.get("/readyz")
    assert r.status_code == 503 and r.json()["checks"]["database"] == "unreachable"


def test_request_id_and_security_headers(api):
    r = api.get("/healthz", headers={"X-Request-ID": "client-supplied-123"})
    assert r.headers["X-Request-ID"] == "client-supplied-123"
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    bad = api.get("/healthz", headers={"X-Request-ID": "x y\n"})
    assert bad.headers["X-Request-ID"] != "x y\n" and len(bad.headers["X-Request-ID"]) == 32


# ---- errors ------------------------------------------------------------------------------


def test_errors_are_rfc7807_problems_without_echoing_input(api):
    r = api.post("/api/test/start", json={"device_id": "not a browser id"})
    assert r.status_code == 422 and r.headers["content-type"] == PROBLEM
    body = r.json()
    assert body["code"] == "validation-error" and body["type"] == "urn:placement:problem:validation-error"
    assert body["instance"] == "/api/test/start" and body["request_id"] == r.headers["X-Request-ID"]
    secret = device_id("secret.person")
    r = api.post("/api/test/start", json={"device_id": secret, "mode": "turbo", "x": 1})
    assert r.status_code == 422 and r.json()["code"] == "validation-error"
    assert secret not in r.text
    # The old email field is gone, and some identity is required.
    assert api.post("/api/test/start", json={"email": "ali@example.com"}).status_code == 422
    assert api.post("/api/test/start", json={}).status_code == 422
    assert api.get("/nope").json()["code"] == "not-found"
    huge = api.post(
        "/api/test/start", content=b"{" + b" " * 70_000 + b"}", headers={"Content-Type": "application/json"}
    )
    assert huge.status_code == 413 and huge.json()["code"] == "payload-too-large"


def test_requests_are_strict(api):
    s = start(api)
    r = api.post(
        "/api/test/answer",
        headers=auth(s["token"]),
        json={
            "position": "0",
            "item_id": s["session"]["current_item_id"],
            "option_id": "unsure",
            "response_time_ms": 1,
        },
    )
    assert r.status_code == 422


def test_unexpected_errors_become_opaque_500s(tmp_path, clock, monkeypatch):
    container = build_container(make_settings(tmp_path), clock=clock)
    monkeypatch.setattr(container.tests, "start", lambda *a, **k: 1 / 0)
    with TestClient(create_app(container=container), raise_server_exceptions=False) as client:
        r = client.post("/api/test/start", json={"device_id": device_id(USER)})
    assert r.status_code == 500 and r.json()["code"] == "internal-error"
    assert "ZeroDivision" not in r.text


# ---- authentication ----------------------------------------------------------------------


def test_session_endpoints_require_a_valid_token_for_the_right_session(api):
    s = start(api)
    sid = s["session"]["session_id"]
    r = api.get(f"/api/test/session/{sid}")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"].startswith("Bearer")
    assert api.get(f"/api/test/session/{sid}", headers=auth("garbage")).json()["code"] == "authentication-failed"
    other = start(api, "veli@example.com")
    assert api.get(f"/api/test/session/{sid}", headers=auth(other["token"])).status_code == 403
    ok = api.get(f"/api/test/session/{sid}", headers=auth(s["token"]))
    assert ok.status_code == 200 and ok.headers["ETag"] == 'W/"0"' and ok.headers["Cache-Control"] == "no-store"


def test_admin_token_is_not_a_session_token(api):
    admin = api.post("/api/admin/login", json={"password": "s3cret"}).json()["token"]
    s = start(api)
    assert api.get(f"/api/test/session/{s['session']['session_id']}", headers=auth(admin)).status_code == 401
    assert api.get("/api/admin/sessions", headers=auth(s["token"])).status_code == 401


# ---- the test flow -----------------------------------------------------------------------


def test_full_test_through_the_api(api):
    s = start(api)
    assert s["resumed"] is False and s["session"]["positions"][0]["answered"] is False
    token, session = s["token"], s["session"]
    session = run_to(api, token, session, TEST_LENGTH)
    assert session["finished"] and session["status"] == "completed" and session["answered"] == TEST_LENGTH
    sid = session["session_id"]
    result = api.get(f"/api/test/result/{sid}?lang=en", headers=auth(token)).json()
    assert result["has_result"] and result["result"]["complete"] and result["card"]["lang"] == "en"
    assert result["effort"]["mode"] == "off" and result["effort"]["low_effort"] is False
    assert result["answered"] == TEST_LENGTH and 0 <= result["result"]["scale"]["position_pct"] <= 100
    assert {d["domain"] for d in result["result"]["domain_scores"]} == {"grammar", "vocabulary", "reading"}
    stored = api.container.sessions.get(sid)
    assert stored.level == result["result"]["level"]
    pdf = api.get(f"/api/test/result/{sid}/pdf?lang=tr", headers=auth(token))
    assert (
        pdf.status_code == 200
        and pdf.content.startswith(b"%PDF")
        and "attachment" in pdf.headers["content-disposition"]
    )
    md = api.get(f"/api/test/result/{sid}/markdown?lang=tr", headers=auth(token))
    assert md.status_code == 200 and result["result"]["level"] in md.text
    tr = api.get(f"/api/test/result/{sid}?lang=tr", headers=auth(token)).json()
    assert tr["card"]["lang"] == "tr" and tr["result"]["level"] == result["result"]["level"]


def test_questions_never_reveal_the_key_or_unserved_items(api):
    s = start(api)
    token, item_id = s["token"], s["session"]["current_item_id"]
    q = api.get(f"/api/test/question/{item_id}", headers=auth(token))
    assert q.status_code == 200
    text = q.text
    item = api.container.items.get(item_id)
    assert "correct" not in text and item.explanation not in text and "difficulty" not in text
    assert {o["text"] for o in q.json()["options"]} == set(item.options) and q.json()["unsure_option_id"] == "unsure"
    unserved = next(i.id for i in api.container.items.bank.items if i.id != item_id)
    assert api.get(f"/api/test/question/{unserved}", headers=auth(token)).status_code == 403
    assert api.get("/api/test/question/NOPE-001", headers=auth(token)).status_code == 403


def test_every_question_can_be_opened_and_answered_at_any_time(api):
    s = start(api)
    token, session = s["token"], s["session"]
    assert session["mode"] == "linear" and len(session["positions"]) == TEST_LENGTH
    for position in (TEST_LENGTH - 1, 1):  # straight to the last question, then to the second
        item_id = session["positions"][position]["item_id"]
        assert api.get(f"/api/test/question/{item_id}", headers=auth(token)).json()["editable"] is True
        r = answer(api, token, session, position=position)
        assert r.status_code == 200, r.text
        session = r.json()
    assert session["current_position"] == 0 and session["answered"] == 2 and not session["ready_to_finish"]


def test_adaptive_parts_are_answered_in_any_order_and_nothing_locks(api):
    s = start(api, mode="adaptive")
    token, session = s["token"], s["session"]
    assert len(session["positions"]) == 10 and session["current_position"] == 0
    assert all(p["editable"] and not p["answered"] for p in session["positions"])
    for position in [9, *range(9)]:  # the last question of the part first, then the rest
        r = answer(api, token, session, position=position)
        assert r.status_code == 200, r.text
        session = r.json()
    assert session["stage_completed"] == 1 and len(session["positions"]) == 20
    assert session["current_stage"] == 2 and session["current_position"] == 10
    first = session["positions"][0]
    changed = answer(api, token, session, position=0, item_id=first["item_id"], option_id="unsure")
    assert changed.status_code == 200 and changed.json()["positions"][:20] == session["positions"][:20]
    unreached = answer(api, token, session, position=25, item_id=first["item_id"], option_id="unsure")
    assert unreached.status_code == 409 and unreached.json()["code"] == "invalid-stage-transition"
    early = api.post("/api/test/finish", json={"abandon": False}, headers=auth(token))
    assert early.status_code == 409 and early.json()["answered"] == 10
    assert "confirm_stage_end" not in json.dumps(api.get("/api/openapi.json").json()["components"])


def test_back_and_change_within_the_part(api):
    s = start(api)
    token = s["token"]
    session = run_to(api, token, s["session"], 4)
    target = session["positions"][1]["item_id"]
    was_correct = api.container.sessions.answers(session["session_id"])[1].is_correct
    new_option = key_option(api, token, target, correct=not was_correct)
    r = answer(api, token, session, position=1, item_id=target, option_id=new_option)
    assert r.status_code == 200 and r.json()["answered"] == 4
    q = api.get(f"/api/test/question/{target}", headers=auth(token)).json()
    assert q["selected_option_id"] == new_option and q["editable"] is True and q["is_current"] is False
    assert api.container.sessions.answers(session["session_id"])[1].changes == 1


def test_if_match_guards_against_stale_writes(api):
    s = start(api)
    token, session = s["token"], s["session"]
    body = {"position": 0, "item_id": session["current_item_id"], "option_id": "unsure", "response_time_ms": 1}
    stale = api.post("/api/test/answer", json=body, headers={**auth(token), "If-Match": 'W/"7"'})
    assert stale.status_code == 412 and stale.json()["code"] == "precondition-failed"
    ok = api.post("/api/test/answer", json=body, headers={**auth(token), "If-Match": 'W/"0"'})
    assert ok.status_code == 200 and ok.headers["ETag"] == 'W/"1"'
    again = api.post("/api/test/answer", json=body, headers={**auth(token), "If-Match": 'W/"0"'})
    assert again.status_code == 200 and again.json()["version"] == 1  # idempotent retry


def test_concurrent_answers_to_one_position_one_wins_cleanly(api):
    s = start(api)
    token, session = s["token"], s["session"]
    item_id = session["current_item_id"]
    options = [o["id"] for o in api.get(f"/api/test/question/{item_id}", headers=auth(token)).json()["options"]]
    statuses: list[int] = []
    barrier = threading.Barrier(4)

    def worker(option_id: str) -> None:
        barrier.wait()
        r = api.post(
            "/api/test/answer",
            headers=auth(token),
            json={"position": 0, "item_id": item_id, "option_id": option_id, "response_time_ms": 1},
        )
        statuses.append(r.status_code)

    threads = [threading.Thread(target=worker, args=(o,)) for o in options]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert statuses.count(200) >= 1 and set(statuses) <= {200, 409}
    assert len(api.container.sessions.answers(session["session_id"])) == 1


def test_abandon_early_gives_no_result_and_no_pdf(api):
    s = start(api)
    token = s["token"]
    session = run_to(api, token, s["session"], 3)
    refused = api.post("/api/test/finish", json={"abandon": False}, headers=auth(token))
    assert refused.status_code == 409
    closed = api.post("/api/test/finish", json={"abandon": True}, headers=auth(token)).json()
    assert closed["status"] == "abandoned" and closed["finished"]
    sid = closed["session_id"]
    result = api.get(f"/api/test/result/{sid}", headers=auth(token)).json()
    assert result["has_result"] is False and result["answered"] == 3 and result["min_items"] == MIN_ITEMS_FOR_RESULT
    assert api.get(f"/api/test/result/{sid}/pdf", headers=auth(token)).status_code == 404
    late = answer(api, token, session, item_id=session["current_item_id"], option_id="unsure")
    assert late.status_code == 409 and late.json()["code"] == "session-closed"


def test_result_of_an_unfinished_test_is_refused(api):
    s = start(api)
    r = api.get(f"/api/test/result/{s['session']['session_id']}", headers=auth(s["token"]))
    assert r.status_code == 409


def test_partial_result_after_ten_answers(api):
    s = start(api)
    run_to(api, s["token"], s["session"], MIN_ITEMS_FOR_RESULT)
    closed = api.post("/api/test/finish", json={"abandon": True}, headers=auth(s["token"])).json()
    result = api.get(f"/api/test/result/{closed['session_id']}", headers=auth(s["token"])).json()
    assert result["has_result"] and result["result"]["complete"] is False


def test_resume_flow_with_token_rotation_and_other_browsers(api):
    s = start(api)
    session = run_to(api, s["token"], s["session"], 4)
    blocked = api.post("/api/test/start", json={"device_id": device_id(USER), "resume_token": s["token"]})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "resumable-session-exists"
    assert (blocked.json()["answered"], blocked.json()["can_resume"]) == (4, True)
    stranger = api.post("/api/test/start", json={"device_id": device_id(USER)})
    assert stranger.json()["can_resume"] is False
    forbidden = api.post("/api/test/start", json={"device_id": device_id(USER), "resume": True})
    assert forbidden.status_code == 403
    resumed = api.post(
        "/api/test/start", json={"device_id": device_id(USER), "resume": True, "resume_token": s["token"]}
    )
    assert resumed.status_code == 200 and resumed.json()["resumed"] is True
    body = resumed.json()
    assert body["session"]["session_id"] == session["session_id"] and body["session"]["answered"] == 4
    assert body["session"]["time_spent_s"] == pytest.approx(16.0)
    sid = session["session_id"]
    assert api.get(f"/api/test/session/{sid}", headers=auth(s["token"])).status_code == 401
    assert api.get(f"/api/test/session/{sid}", headers=auth(body["token"])).status_code == 200
    fresh = api.post("/api/test/start", json={"device_id": device_id(USER), "force_new": True})
    assert fresh.status_code == 201 and fresh.json()["session"]["attempt_no"] == 2


def test_retake_gets_new_items(api):
    first = start(api)
    done = run_to(api, first["token"], first["session"], TEST_LENGTH)
    second = start(api)
    redo = run_to(api, second["token"], second["session"], TEST_LENGTH)
    assert redo["attempt_no"] == 2
    assert not {p["item_id"] for p in done["positions"]} & {p["item_id"] for p in redo["positions"]}


def test_idle_session_expires_with_410(api, clock):
    s = start(api)
    clock.advance(hours=3)
    r = api.get(f"/api/test/session/{s['session']['session_id']}", headers=auth(s["token"]))
    assert r.status_code == 410 and r.json()["code"] == "session-expired"
    assert api.container.sessions.get(s["session"]["session_id"]).status == "timeout"
    assert start(api)["session"]["attempt_no"] == 2


def test_fixed_mode_is_hidden_unless_allowed(api, tmp_path, clock):
    r = api.post("/api/test/start", json={"device_id": device_id(USER), "mode": "fixed"})
    assert r.status_code == 404 and r.json()["code"] == "feature-disabled"
    container = build_container(make_settings(tmp_path / "f", allow_fixed_mode=True), clock=clock)
    with TestClient(create_app(container=container)) as client:
        assert client.post("/api/test/start", json={"device_id": device_id(USER), "mode": "fixed"}).status_code == 201


def test_client_ip_reads_forwarded_for_from_the_trusted_end(tmp_path, clock):
    container = build_container(make_settings(tmp_path, rate_limit_per_minute=1, proxy_hops=1), clock=clock)
    with TestClient(create_app(container=container)) as client:

        def start_from(header: str) -> int:
            return client.post(
                "/api/test/start",
                json={"device_id": device_id("u@x.io"), "force_new": True},
                headers={"X-Forwarded-For": header},
            ).status_code

        assert start_from("1.1.1.1, 10.0.0.1") == 201
        # A forged left-most entry does not give a fresh budget: the trusted (right-most) hop is the same.
        assert start_from("9.9.9.9, 10.0.0.1") == 429
        assert start_from("10.0.0.2") == 201


def test_start_is_rate_limited_per_client(tmp_path, clock):
    container = build_container(make_settings(tmp_path, rate_limit_per_minute=3), clock=clock)
    with TestClient(create_app(container=container)) as client:
        codes = [
            client.post("/api/test/start", json={"device_id": device_id(f"u{i}@x.io")}).status_code for i in range(4)
        ]
        assert codes == [201, 201, 201, 429]
        last = client.post("/api/test/start", json={"device_id": device_id("z@x.io")})
    assert last.json()["code"] == "rate-limited" and int(last.headers["Retry-After"]) >= 1


# ---- admin -------------------------------------------------------------------------------


def test_admin_is_absent_without_a_password(tmp_path, clock):
    container = build_container(make_settings(tmp_path, admin_password=""), clock=clock)
    with TestClient(create_app(container=container)) as client:
        assert client.post("/api/admin/login", json={"password": "x"}).status_code == 404
        assert client.get("/api/admin/sessions", headers=auth("x")).status_code == 404
        assert client.get("/api/meta").json()["admin_enabled"] is False


def test_admin_login_listing_exposure_and_exports_contain_no_identifier(api):
    assert api.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    s = start(api, "ayse")
    run_to(api, s["token"], s["session"], 3)
    token = api.post("/api/admin/login", json={"password": "s3cret"}).json()["token"]
    listing = api.get("/api/admin/sessions?limit=10", headers=auth(token)).json()
    assert listing["total"] == 1 and len(listing["sessions"][0]["user_hash_prefix"]) == 10
    exposure = api.get("/api/admin/exposure", headers=auth(token)).json()
    assert len(exposure) == len(api.container.items.bank) and exposure[0]["count"] == 1
    sessions_csv = api.get("/api/admin/export/sessions.csv", headers=auth(token))
    responses_csv = api.get("/api/admin/export/responses.csv", headers=auth(token))
    assert sessions_csv.headers["content-type"].startswith("text/csv")
    assert len(responses_csv.text.strip().splitlines()) == 4
    for text in (json.dumps(listing), sessions_csv.text, responses_csv.text):
        assert device_id("ayse") not in text


# ---- observability -----------------------------------------------------------------------


def test_metrics_count_domain_events(api, clock):
    s = start(api)
    clock.advance(minutes=9)
    run_to(api, s["token"], s["session"], TEST_LENGTH)
    abandoned = start(api, "b@x.io")
    api.post("/api/test/finish", json={"abandon": True}, headers=auth(abandoned["token"]))
    text = api.get("/metrics").text
    assert 'placement_session_status_total{status="completed"} 1.0' in text
    assert 'placement_session_status_total{status="abandoned"} 1.0' in text
    assert "placement_theta_distribution_count 1.0" in text
    assert 'placement_test_duration_seconds_count{status="completed"} 1.0' in text
    exposure = [line for line in text.splitlines() if line.startswith("placement_item_exposure_total{")]
    assert sum(float(line.rsplit(" ", 1)[1]) for line in exposure) == TEST_LENGTH
    assert 'route="/api/test/answer"' in text


def test_logs_are_json_with_request_and_session_context(api, capsys):
    configure_logging(level="INFO", json=True)  # bind the handler to the captured stdout
    capsys.readouterr()
    start(api)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    started = next(line for line in lines if line["event"] == "session_started")
    assert {"request_id", "session_id", "attempt_no", "user_hash"} <= set(started)
    assert len(started["user_hash"]) == 12
    assert all(device_id(USER) not in json.dumps(line) for line in lines)
