"""Revocable public result shares.

A share links an opaque, HMAC-signed ``share_id`` to a completed session. The
session id never appears in a public URL; revoking a share sets ``revoked_at``,
after which verification answers 404.

Revision ID: 0005_shares
Revises: 0004_listening
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_shares"
down_revision = "0004_listening"
branch_labels = None
depends_on = None


def _timestamp() -> sa.types.TypeEngine[object]:
    return sa.DateTime(timezone=True) if op.get_bind().dialect.name == "postgresql" else sa.Text()


def upgrade() -> None:
    op.create_table(
        "shares",
        sa.Column("share_id", sa.String(64), primary_key=True),
        sa.Column("session_id", sa.String(64), sa.ForeignKey("sessions.session_id"), nullable=False),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.Column("revoked_at", _timestamp()),
    )
    op.create_index("shares_session", "shares", ["session_id"])


def downgrade() -> None:
    op.drop_index("shares_session", table_name="shares")
    op.drop_table("shares")
