"""Three plans: starter, growth, pro (was free, pro)

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-13

Existing "free" shops become "starter"; "pro" shops stay "pro" so nobody loses a feature they had.
Anything unrecognised also becomes "starter".
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE businesses SET plan = 'starter' WHERE plan NOT IN ('starter', 'growth', 'pro')"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE businesses SET plan = 'free' WHERE plan IN ('starter', 'growth')"))
