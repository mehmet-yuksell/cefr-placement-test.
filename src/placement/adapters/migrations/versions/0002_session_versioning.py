"""Optimistic locking and integrity constraints for multi-instance use.

* ``sessions.version``: incremented by every write; writers compare-and-set it.
* unique (user_hash, attempt_no): two concurrent starts cannot share an attempt.
* (status, last_activity_at) index: the idle-session expiry sweep.

Revision ID: 0002_session_versioning
Revises: 0001_baseline
Create Date: 2026-11-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_session_versioning"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sessions") as batch:
        batch.add_column(sa.Column("version", sa.Integer, nullable=False, server_default="0"))
    op.create_index("sessions_user_attempt", "sessions", ["user_hash", "attempt_no"], unique=True)
    op.create_index("sessions_status_activity", "sessions", ["status", "last_activity_at"])


def downgrade() -> None:
    op.drop_index("sessions_status_activity", table_name="sessions")
    op.drop_index("sessions_user_attempt", table_name="sessions")
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("version")
