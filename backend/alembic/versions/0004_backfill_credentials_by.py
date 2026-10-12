"""Logins created before password tracking: assume a partner may know them (fail closed)

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Before 0003 nobody recorded who set a shop login's password. If a partner existed by then, list those logins
    # under the earliest partner so the main admin sees them and can rotate them; with no partner it's a no-op.
    op.execute(sa.text(
        "UPDATE users SET credentials_by = (SELECT p.id FROM users p WHERE p.is_admin = :t AND p.email <> :main "
        "ORDER BY p.created_at LIMIT 1) WHERE credentials_by IS NULL AND is_admin = :f"
    ).bindparams(t=True, f=False, main="admin@local.invalid"))


def downgrade() -> None:
    pass  # provenance can't be un-learned; leaving the values is harmless
