"""Store the time of an answer's first view separately.

``responses.response_time_s`` accumulates every revisit of an item, so it
cannot tell a rapid first guess from a slow one. ``first_response_time_s`` is
written once, with the answer, and never updated. Existing rows are back-filled
only where the answer was never changed (``changes = 0``): there the two times
are equal. Changed answers keep NULL, which scoring treats as "unknown",
never as a rapid guess.

Revision ID: 0003_first_view_time
Revises: 0002_session_versioning
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_first_view_time"
down_revision = "0002_session_versioning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("responses") as batch:
        batch.add_column(sa.Column("first_response_time_s", sa.Float, nullable=True))
    op.execute("UPDATE responses SET first_response_time_s = response_time_s WHERE changes = 0")


def downgrade() -> None:
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("first_response_time_s")
