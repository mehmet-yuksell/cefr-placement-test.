"""Listening: remember whether a session had a listening quota, and count clip plays per answer.

* ``sessions.listening``: the engine's content quotas depend on whether listening was enabled when the
  session started; replaying the session must use the same quotas even if the setting changes later.
* ``responses.play_count``: how many times the answer's clip was played (NULL for items without audio).

Revision ID: 0004_listening
Revises: 0003_first_view_time
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_listening"
down_revision = "0003_first_view_time"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Plain ADD COLUMN, not batch mode: on SQLite a batch with an expression default rebuilds the table, and
    # dropping ``sessions`` fails while ``responses`` rows reference it (foreign keys are on).
    op.add_column("sessions", sa.Column("listening", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("responses", sa.Column("play_count", sa.Integer, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("play_count")
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("listening")
