"""(no-op) Logins from before password tracking keep credentials_by NULL

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-12

An earlier version assigned them to the earliest partner, which missed other partners. The app now treats a NULL
setter as "any partner may know it" instead, so there is nothing to backfill.
"""

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
