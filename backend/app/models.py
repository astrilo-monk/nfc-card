"""Relational schema. Every tenant-owned table carries business_id (indexed, FK with cascade)
so that authorization and Postgres RLS can both filter on it directly."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, new_id, utcnow

ROLES = ("owner", "manager", "viewer")
ADMIN_LOGIN = "admin@local.invalid"  # the main admin's stored login; the env username maps to it
REVIEW_SOURCES = ("google", "csv", "sample", "qr", "places")  # qr = our customer page; places = Places API preview
SENTIMENTS = ("positive", "neutral", "negative")


def _id() -> Mapped[str]:
    return mapped_column(String(32), primary_key=True, default=new_id)


def _created() -> Mapped[datetime]:
    return mapped_column(UTCDateTime, default=utcnow, nullable=False)


def _business_fk() -> Mapped[str]:
    return mapped_column(String(32), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False)


# --- Accounts -------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = _id()
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)  # stored lowercased
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Platform admin (you): sees and manages every business. Clients are per-business "viewer" members.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The admin who last set this login's password. Only another admin-set password replaces it: a self-service
    # change can't prove the real owner made it (anyone who knew the password could have).
    credentials_by: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created()

    @property
    def is_main_admin(self) -> bool:
        """You (ADMIN_USERNAME/ADMIN_PASSWORD in env). Other admins are partners you can switch off."""
        return self.email == ADMIN_LOGIN


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = _created()


# --- Businesses -----------------------------------------------------------------


class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    website: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    address: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    brand_color: Mapped[str] = mapped_column(String(7), default="#0f766e", nullable=False)
    welcome_message: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_content_type: Mapped[str | None] = mapped_column(String(40))
    logo_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    default_language: Mapped[str] = mapped_column(String(5), default="en", nullable=False)
    default_tone: Mapped[str] = mapped_column(String(20), default="natural", nullable=False)
    reply_tone: Mapped[str] = mapped_column(String(20), default="professional", nullable=False)
    plan: Mapped[str] = mapped_column(String(20), default="starter", nullable=False)  # starter | growth | pro (app/plans.py)
    # Paused (e.g. rent unpaid): client logins are blocked; the QR page keeps working.
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)

    locations: Mapped[list["Location"]] = relationship(back_populates="business", cascade="all, delete-orphan", passive_deletes=True)


class Membership(Base):
    __tablename__ = "business_memberships"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id"),
        CheckConstraint("role IN ('owner','manager','viewer')", name="ck_membership_role"),
    )
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = _created()

    user: Mapped[User] = relationship()


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("business_id", "google_location_name"),)
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    google_review_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    google_account_name: Mapped[str | None] = mapped_column(String(100))  # "accounts/123"
    google_location_name: Mapped[str | None] = mapped_column(String(100))  # "locations/456"
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = _created()

    business: Mapped[Business] = relationship(back_populates="locations")


class GoogleConnection(Base):
    __tablename__ = "google_connections"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = mapped_column(String(32), ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False)
    google_email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    scopes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)  # active | revoked | error
    last_error: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    connected_by: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)


# --- Reviews ----------------------------------------------------------------------


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        # Re-syncs and re-imports update instead of duplicating.
        UniqueConstraint("location_id", "source", "external_id", name="uq_review_external"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"),
        Index("ix_reviews_business_created", "business_id", "review_created_at"),
        Index("ix_reviews_business_rating", "business_id", "rating"),
    )
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    location_id: Mapped[str] = mapped_column(String(32), ForeignKey("locations.id", ondelete="CASCADE"), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    author_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    review_created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    review_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    owner_reply_text: Mapped[str | None] = mapped_column(Text)
    owner_reply_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    sentiment: Mapped[str] = mapped_column(String(10), nullable=False)
    sentiment_score: Mapped[float] = mapped_column(default=0.0, nullable=False)
    themes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{"theme","polarity"}]
    # QR-page reviews: ticked chips (problems for 1-3 stars, likes for 4-5) and complaint handling.
    issues: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    imported_at: Mapped[datetime] = _created()

    location: Mapped[Location] = relationship()
    responses: Mapped[list["ReviewResponse"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", passive_deletes=True, order_by="ReviewResponse.created_at.desc()"
    )


class ReviewResponse(Base):
    __tablename__ = "review_responses"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    review_id: Mapped[str] = mapped_column(String(32), ForeignKey("reviews.id", ondelete="CASCADE"), index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="draft", nullable=False)  # draft | published | failed
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)

    review: Mapped[Review] = relationship(back_populates="responses")


# --- QR / customer flow -------------------------------------------------------------


class ReviewLink(Base):
    __tablename__ = "review_links"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    location_id: Mapped[str] = mapped_column(String(32), ForeignKey("locations.id", ondelete="CASCADE"), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(80), default="Counter QR", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    scan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    draft_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    google_click_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = _created()

    location: Mapped[Location] = relationship()


class AIDraft(Base):
    """Customer review drafts. Purged after DRAFT_RETENTION_DAYS."""

    __tablename__ = "ai_drafts"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    link_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("review_links.id", ondelete="SET NULL"))
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(5), nullable=False)
    tone: Mapped[str] = mapped_column(String(20), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_text: Mapped[str] = mapped_column(Text, nullable=False)
    generic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True, nullable=False)


class AIKey(Base):
    """Extra AI keys for one business, tried in order before the server's default key."""

    __tablename__ = "ai_keys"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    label: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)  # groq | openai | openai_compatible | anthropic
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    base_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    api_key_enc: Mapped[str] = mapped_column(Text, nullable=False)
    key_hint: Mapped[str] = mapped_column(String(12), default="", nullable=False)  # last 4 chars, for display
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = _created()


# --- Analytics, jobs, audit ---------------------------------------------------------------


class InsightSnapshot(Base):
    __tablename__ = "insight_snapshots"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    date_from: Mapped[datetime | None] = mapped_column(UTCDateTime)
    date_to: Mapped[datetime | None] = mapped_column(UTCDateTime)
    review_count: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True, nullable=False)


class Job(Base):
    """Background work: PDF reports and Google syncs."""

    __tablename__ = "jobs"
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # report_pdf | google_sync | places_import
    status: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)  # pending|running|done|failed
    params: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    file_data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    file_name: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class AIUsage(Base):
    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_business_created", "business_id", "created_at"),)
    id: Mapped[str] = _id()
    business_id: Mapped[str] = _business_fk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # review_draft | owner_reply | insights
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_business_created", "business_id", "created_at"),)
    id: Mapped[str] = _id()
    business_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("businesses.id", ondelete="CASCADE"))
    user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = _created()

