"""Free navigation: keep the correctness each answer had when its part was routed.

At the end of a part (stage) theta is estimated from that part's answers and the next part's items are chosen
from it. Answers may now be changed at any time, including after their part ended, so the service replays a
session with the correctness each answer had at that moment, ``responses.routed_correct``, while scoring uses the
current ``is_correct``. It is set for a whole block (an adaptive part, or a whole linear form) when its last
missing answer arrives; NULL means the block is still open.

Existing rows are backfilled with ``is_correct``: until now a part's answers were locked when it ended, so their
current correctness is exactly the one that routed the test.

Revision ID: 0006_routing_answers
Revises: 0005_shares
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_routing_answers"
down_revision = "0005_shares"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("responses", sa.Column("routed_correct", sa.Integer, nullable=True))
    op.execute("UPDATE responses SET routed_correct = is_correct")


def downgrade() -> None:
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("routed_correct")
