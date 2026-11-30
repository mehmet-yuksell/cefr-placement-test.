"""The Vercel deployment: the ASGI entry module and the environment names hosting integrations inject."""

from __future__ import annotations

import importlib
import sys

from fastapi.testclient import TestClient

from placement_api.settings import Settings


def test_hosted_database_and_redis_urls_are_picked_up_and_normalised(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pw@db.example.com/app?sslmode=require")
    monkeypatch.setenv("KV_URL", "rediss://default:token@cache.example.com:6379")
    settings = Settings()
    assert settings.database_url == "postgresql+psycopg://user:pw@db.example.com/app?sslmode=require"
    assert settings.redis_url is not None and settings.redis_url.get_secret_value().startswith("rediss://")
    monkeypatch.setenv("PLACEMENT_DATABASE_URL", "postgresql://own@host/db")  # the explicit name wins
    assert Settings().database_url == "postgresql+psycopg://own@host/db"
    assert Settings(database_url="sqlite:///x.db").database_url == "sqlite:///x.db"


def test_the_vercel_entrypoint_serves_the_api(monkeypatch, tmp_path):
    monkeypatch.setenv("PLACEMENT_DATABASE_URL", f"sqlite:///{(tmp_path / 'v.db').as_posix()}")
    monkeypatch.setenv("PLACEMENT_AUTO_MIGRATE", "true")
    monkeypatch.setenv("PLACEMENT_EXPIRY_SWEEP_SECONDS", "0")
    monkeypatch.setattr(sys, "path", list(sys.path))
    module = (
        importlib.reload(sys.modules["vercel_app"])
        if "vercel_app" in sys.modules
        else importlib.import_module("vercel_app")
    )
    with TestClient(module.app) as client:
        meta = client.get("/api/meta")
        assert meta.status_code == 200 and meta.json()["test_length"] == 28
        started = client.post("/api/test/start", json={"device_id": "A" * 22})
        assert started.status_code == 201 and started.json()["session"]["mode"] == "linear"
    client.app.state.container.close()
