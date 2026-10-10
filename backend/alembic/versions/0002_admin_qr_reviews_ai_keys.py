"""admin role, paused businesses, QR-page reviews, per-business AI keys

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-10
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_POLICY = ("CREATE POLICY tenant_isolation ON {t} "
           "USING (current_setting('app.bypass_rls', true) = 'on' OR business_id = current_setting('app.business_id', true)) "
           "WITH CHECK (current_setting('app.bypass_rls', true) = 'on' OR business_id = current_setting('app.business_id', true))")


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("businesses") as b:
        b.add_column(sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("reviews") as b:
        b.add_column(sa.Column("issues", sa.JSON(), nullable=False, server_default="[]"))
        b.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "ai_keys",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("business_id", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("base_url", sa.String(length=300), nullable=False),
        sa.Column("api_key_enc", sa.Text(), nullable=False),
        sa.Column("key_hint", sa.String(length=12), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=300), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_keys_business_id"), "ai_keys", ["business_id"], unique=False)

    # Private feedback now lives in reviews (source='qr', rating <= 3) so it shows up in stats and reports too.
    op.drop_table("feedback_submissions")

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE ai_keys ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE ai_keys FORCE ROW LEVEL SECURITY")
        op.execute(_POLICY.format(t="ai_keys"))


def downgrade() -> None:
    op.create_table(
        "feedback_submissions",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("business_id", sa.String(length=32), nullable=False),
        sa.Column("location_id", sa.String(length=32), nullable=True),
        sa.Column("link_id", sa.String(length=32), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("contact", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["link_id"], ["review_links.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feedback_submissions_business_id", "feedback_submissions", ["business_id"])
    op.create_index("ix_feedback_submissions_created_at", "feedback_submissions", ["created_at"])
    op.drop_index(op.f("ix_ai_keys_business_id"), table_name="ai_keys")
    op.drop_table("ai_keys")
    with op.batch_alter_table("reviews") as b:
        b.drop_column("resolved_at")
        b.drop_column("issues")
    with op.batch_alter_table("businesses") as b:
        b.drop_column("is_paused")
    with op.batch_alter_table("users") as b:
        b.drop_column("is_admin")
