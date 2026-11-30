"""Test helpers shared by the repository, service and API tests."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, text

KEY = bytes(range(32))


@dataclass
class FakeClock:
    """A controllable clock for the application services."""

    current: datetime = field(default_factory=lambda: datetime(2026, 11, 5, 9, 0, tzinfo=UTC))

    def now(self) -> datetime:
        return self.current

    def advance(self, **delta: float) -> None:
        self.current += timedelta(**delta)


def postgres_url() -> str | None:
    """The PostgreSQL URL for the optional database tests, if configured."""
    return os.environ.get("PLACEMENT_TEST_DATABASE_URL") or None


def reset_postgres(engine: Engine) -> None:
    """Drop everything the migrations create so each test starts from an empty database.

    The table list comes from the schema metadata, so a table added by a new migration is dropped too.
    """
    from placement.adapters.sql import metadata

    metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
