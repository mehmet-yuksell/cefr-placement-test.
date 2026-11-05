"""The placement-api command line: migrations and the idle-session sweep."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect

from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.repositories import NewSession
from placement_api import cli


@pytest.fixture
def env(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    monkeypatch.setenv("PLACEMENT_DATABASE_URL", url)
    monkeypatch.setenv("PLACEMENT_SECRET_KEY", "ef" * 32)
    monkeypatch.setenv("PLACEMENT_LOG_JSON", "false")
    return url


def test_migrate_creates_the_schema_and_is_idempotent(env):
    assert cli.main(["migrate"]) == 0
    assert cli.main(["migrate"]) == 0
    tables = set(inspect(make_engine(env)).get_table_names())
    assert {"sessions", "responses", "item_exposure", "alembic_version"} <= tables


def test_expire_idle_closes_old_sessions(env, capsys):
    cli.main(["migrate"])
    repo = SqlSessionRepository(make_engine(env))
    old = datetime.now(UTC) - timedelta(days=1)
    repo.start_attempt(NewSession("s1", "h", "adaptive", None, 1, 28, "t", old))
    capsys.readouterr()
    assert cli.main(["expire-idle"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "1"
    assert repo.get("s1").status == "timeout"


def test_production_refuses_to_start_without_a_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("PLACEMENT_ENVIRONMENT", "production")
    monkeypatch.delenv("PLACEMENT_SECRET_KEY", raising=False)
    monkeypatch.setenv("PLACEMENT_DATABASE_URL", f"sqlite:///{(tmp_path / 'p.db').as_posix()}")
    with pytest.raises(ValueError, match="PLACEMENT_SECRET_KEY"):
        cli.main(["migrate"])
