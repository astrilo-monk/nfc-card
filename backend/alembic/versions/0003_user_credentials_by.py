"""users.credentials_by: the admin who last set a login's password

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-11
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("credentials_by", sa.String(32), nullable=True))
        b.create_foreign_key("fk_users_credentials_by", "users", ["credentials_by"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_constraint("fk_users_credentials_by", type_="foreignkey")
        b.drop_column("credentials_by")
