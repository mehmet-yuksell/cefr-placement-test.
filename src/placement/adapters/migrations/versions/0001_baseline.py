"""Baseline: the schema of the original Streamlit app.

A database created by the Streamlit version (no ``alembic_version`` table)
already has these tables; they are left as they are, and only the two
columns that app added through ad-hoc migrations are created if missing.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def _timestamp() -> sa.types.TypeEngine[object]:
    return sa.DateTime(timezone=True) if op.get_bind().dialect.name == "postgresql" else sa.Text()


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "sessions" not in tables:
        op.create_table(
            "sessions",
            sa.Column("session_id", sa.String(64), primary_key=True),
            sa.Column("user_hash", sa.String(64), nullable=False),
            sa.Column("attempt_no", sa.Integer, nullable=False),
            sa.Column("mode", sa.String(16), nullable=False),
            sa.Column("seed", sa.BigInteger, nullable=False),
            sa.Column("test_length", sa.Integer, nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("started_at", _timestamp(), nullable=False),
            sa.Column("last_activity_at", _timestamp(), nullable=False),
            sa.Column("completed_at", _timestamp()),
            sa.Column("theta", sa.Float),
            sa.Column("se", sa.Float),
            sa.Column("level", sa.String(2)),
            sa.Column("scaled_score", sa.Integer),
            sa.Column("flags_json", sa.Text, nullable=False, server_default="[]"),
            sa.Column("engine_json", sa.Text),
            sa.Column("resume_token_hash", sa.String(64)),
        )
        op.create_index("sessions_user", "sessions", ["user_hash"])
    elif "resume_token_hash" not in {c["name"] for c in inspector.get_columns("sessions")}:
        op.add_column("sessions", sa.Column("resume_token_hash", sa.String(64)))
    if "responses" not in tables:
        op.create_table(
            "responses",
            sa.Column("session_id", sa.String(64), sa.ForeignKey("sessions.session_id"), nullable=False),
            sa.Column("position", sa.Integer, nullable=False),
            sa.Column("item_id", sa.String(32), nullable=False),
            sa.Column("item_version", sa.Integer, nullable=False),
            sa.Column("stage", sa.Integer, nullable=False),
            sa.Column("chosen_option", sa.Text, nullable=False),
            sa.Column("is_correct", sa.Integer, nullable=False),
            sa.Column("response_time_s", sa.Float, nullable=False),
            sa.Column("answered_at", _timestamp(), nullable=False),
            sa.Column("changes", sa.Integer, nullable=False, server_default="0"),
            sa.PrimaryKeyConstraint("session_id", "position"),
        )
    elif "changes" not in {c["name"] for c in inspector.get_columns("responses")}:
        op.add_column("responses", sa.Column("changes", sa.Integer, nullable=False, server_default="0"))
    if "item_exposure" not in tables:
        op.create_table(
            "item_exposure",
            sa.Column("item_id", sa.String(32), primary_key=True),
            sa.Column("count", sa.Integer, nullable=False),
        )


def downgrade() -> None:
    op.drop_table("item_exposure")
    op.drop_table("responses")
    op.drop_table("sessions")
