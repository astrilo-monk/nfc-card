import ipaddress
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Generic, Literal, TypeVar
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.config import get_settings

Lang = Literal["en", "hi", "bn"]
Tone = Literal["natural", "concise", "detailed", "professional"]
Role = Literal["owner", "manager", "viewer"]
T = TypeVar("T")

# Date filters are whole days in Indian Standard Time (no DST).
IST = timezone(timedelta(hours=5, minutes=30))

GOOGLE_REVIEW_HOSTS = ("google.com", "google.co.in", "g.page", "goo.gl", "maps.app.goo.gl", "g.co")


def day_range(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    """Inclusive local-day range -> [start, end) UTC datetimes."""
    start = datetime.combine(date_from, time.min, IST).astimezone(timezone.utc) if date_from else None
    end = datetime.combine(date_to + timedelta(days=1), time.min, IST).astimezone(timezone.utc) if date_to else None
    return start, end


def validate_google_review_url(v: str) -> str:
    v = (v or "").strip()
    if not v:
        return ""
    u = urlparse(v)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not any(host == h or host.endswith("." + h) for h in GOOGLE_REVIEW_HOSTS):
        raise ValueError("Must be an https Google review link (e.g. https://g.page/r/... or https://search.google.com/local/writereview?placeid=...)")
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# --- Auth ---------------------------------------------------------------------------------------


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginIn(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=320)
    email: EmailStr | None = None
    password: str = Field(max_length=128)

    @model_validator(mode="after")
    def _requires_login_identifier(self):
        if not self.username and not self.email:
            raise ValueError("Username or email is required")
        return self


class UserOut(ORM):
    id: str
    email: str  # login name (an email or a username)
    name: str
    is_admin: bool = False
    is_main_admin: bool = False


class UpdateMeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ResetRequestIn(BaseModel):
    email: EmailStr


class ResetConfirmIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=128)


# --- Business -------------------------------------------------------------------------------------


class BusinessFields(BaseModel):
    category: str = Field("", max_length=80)
    phone: str = Field("", max_length=40)
    email: EmailStr | Literal[""] = ""
    website: str = Field("", max_length=300)
    address: str = Field("", max_length=300)
    brand_color: str = Field("#0f766e", pattern=r"^#[0-9a-fA-F]{6}$")
    welcome_message: str = Field("", max_length=200)
    default_language: Lang = "en"
    default_tone: Tone = "natural"
    reply_tone: Tone = "professional"

    @field_validator("website")
    @classmethod
    def _website(cls, v: str) -> str:
        if v and urlparse(v).scheme not in ("http", "https"):
            raise ValueError("Website must start with http:// or https://")
        return v


class BusinessCreate(BusinessFields):
    name: str = Field(min_length=1, max_length=120)
    google_review_url: str = Field("", max_length=500)

    @field_validator("google_review_url")
    @classmethod
    def _url(cls, v):
        return validate_google_review_url(v)


class BusinessUpdate(BusinessFields):
    # All optional for PATCH; only provided fields are applied.
    name: str | None = Field(None, min_length=1, max_length=120)
    category: str | None = Field(None, max_length=80)
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | Literal[""] | None = None
    website: str | None = Field(None, max_length=300)
    address: str | None = Field(None, max_length=300)
    brand_color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    welcome_message: str | None = Field(None, max_length=200)
    default_language: Lang | None = None
    default_tone: Tone | None = None
    reply_tone: Tone | None = None


class BusinessOut(ORM):
    id: str
    name: str
    category: str
    phone: str
    email: str
    website: str
    address: str
    brand_color: str
    welcome_message: str
    default_language: str
    default_tone: str
    reply_tone: str
    plan: str
    features: list[str] = []
    limits: dict[str, int] = {}
    logo_url: str | None = None
    role: str | None = None
    created_at: datetime


class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str = Field("", max_length=300)
    google_review_url: str = Field("", max_length=500)

    @field_validator("google_review_url")
    @classmethod
    def _url(cls, v):
        return validate_google_review_url(v)


class LocationUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    address: str | None = Field(None, max_length=300)
    google_review_url: str | None = Field(None, max_length=500)

    @field_validator("google_review_url")
    @classmethod
    def _url(cls, v):
        return v if v is None else validate_google_review_url(v)


class LocationOut(ORM):
    id: str
    name: str
    address: str
    google_review_url: str
    google_location_name: str | None
    last_synced_at: datetime | None
    created_at: datetime


class LinkIn(BaseModel):
    location_id: str
    label: str = Field("Counter QR", min_length=1, max_length=80)


class LinkUpdate(BaseModel):
    label: str | None = Field(None, min_length=1, max_length=80)
    is_active: bool | None = None


class LinkOut(ORM):
    id: str
    location_id: str
    slug: str
    label: str
    is_active: bool
    scan_count: int
    draft_count: int
    google_click_count: int
    created_at: datetime
    url: str = ""
    location_name: str = ""
    google_review_url: str = ""


class MemberIn(BaseModel):
    email: EmailStr
    role: Role


class MemberOut(BaseModel):
    user_id: str
    email: str
    name: str
    role: str


# --- Reviews -------------------------------------------------------------------------------------


class ResponseOut(ORM):
    id: str
    text: str
    status: str
    ai_generated: bool
    error: str
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReviewOut(ORM):
    id: str
    source: str
    location_id: str
    author_name: str
    rating: int
    text: str
    review_created_at: datetime
    owner_reply_text: str | None
    owner_reply_at: datetime | None
    sentiment: str
    sentiment_score: float
    themes: list[dict]
    issues: list[str] = []
    resolved_at: datetime | None = None


class ReviewDetail(ReviewOut):
    responses: list[ResponseOut]
    location_name: str = ""


class ResponseIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class GenerateReplyIn(BaseModel):
    tone: Tone | None = None
    language: Lang | None = None


class ComplaintUpdate(BaseModel):
    resolved: bool


class JobOut(ORM):
    id: str
    kind: str
    status: str
    params: dict
    result: dict
    error: str
    file_name: str | None
    created_at: datetime
    finished_at: datetime | None


class RangeIn(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    location_id: str | None = None


class GoogleLinkIn(BaseModel):
    account_name: str = Field(pattern=r"^accounts/[0-9A-Za-z_-]+$")
    location_name: str = Field(pattern=r"^locations/[0-9A-Za-z_-]+$")
    review_url: str = Field("", max_length=500)

    @field_validator("review_url")
    @classmethod
    def _url(cls, v):
        return validate_google_review_url(v)


# --- Public (customer) -----------------------------------------------------------------------------


class PublicLinkOut(BaseModel):
    business_name: str
    category: str
    location_name: str
    address: str
    brand_color: str
    welcome_message: str
    logo_url: str | None
    google_review_url: str
    default_language: str
    default_tone: str


class SuggestIn(BaseModel):
    rating: int = Field(ge=4, le=5)
    liked: list[str] = Field(default_factory=list, max_length=10)
    text: str = Field("", max_length=500)
    language: Lang = "en"


class SuggestOut(BaseModel):
    suggestions: list[str]


class QrReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field("", max_length=2000)
    chips: list[str] = Field(default_factory=list, max_length=10)


class QrReviewOut(BaseModel):
    customer_label: str


class EventIn(BaseModel):
    type: Literal["google_click"]


# --- Admin (platform owner) --------------------------------------------------------------------------

Username = Field(pattern=r"^[a-z0-9][a-z0-9._@-]{2,63}$", description="lowercase letters, digits, . _ - @")
AIProviderName = Literal["groq", "openai", "openai_compatible", "anthropic"]


class ClientIn(BaseModel):
    username: str = Username
    password: str = Field(min_length=8, max_length=128)
    name: str = Field("", max_length=120)


class PartnerOut(ORM):
    id: str
    email: str
    name: str
    is_active: bool
    created_at: datetime
    blocked_by_setting: bool = False  # PARTNERS_DISABLED on the server
    known_logins: list[str] = []  # shop logins whose password this partner set last; rotate them after a switch-off


class RotatedLogin(BaseModel):
    username: str
    password: str
    businesses: list[str]


class PartnerUpdate(BaseModel):
    is_active: bool


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


PlanName = Literal["starter", "growth", "pro"]


class AdminBusinessIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field("", max_length=80)
    phone: str = Field("", max_length=40)
    address: str = Field("", max_length=300)
    google_review_url: str = Field("", max_length=500)
    default_language: Lang = "en"
    client_username: str = Username
    client_password: str = Field(min_length=8, max_length=128)
    plan: PlanName = "starter"

    @field_validator("google_review_url")
    @classmethod
    def _url(cls, v):
        return validate_google_review_url(v)


class AdminBusinessUpdate(BaseModel):
    is_paused: bool | None = None
    plan: PlanName | None = None


class ClientOut(BaseModel):
    user_id: str
    username: str
    name: str


class AIKeyIn(BaseModel):
    provider: AIProviderName
    model: str = Field(min_length=1, max_length=100)
    api_key: str = Field(min_length=8, max_length=500)
    base_url: str = Field("", max_length=300)
    label: str = Field("", max_length=60)

    @field_validator("base_url")
    @classmethod
    def _base(cls, v):
        v = v.strip().rstrip("/")
        if not v:
            return v
        u = urlparse(v)
        host = (u.hostname or "").lower()
        if u.scheme == "http" and host in ("localhost", "127.0.0.1") and not get_settings().is_production:
            return v  # a local model server while developing
        try:
            ipaddress.ip_address(host)
            is_ip = True
        except ValueError:
            is_ip = False
        # The server calls this URL: no IPs, local names or user@host tricks that reach internal services.
        # A real domain ends in letters; "127.1" or "0x7f.0.0.1" don't, yet Linux resolves them to this server.
        tld_ok = bool(re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", host.rsplit(".", 1)[-1]))
        if u.scheme != "https" or u.username or u.password or not host or is_ip or "." not in host or not tld_ok                 or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("Base URL must be the vendor's public https address (e.g. https://openrouter.ai/api/v1)")
        return v


class AIKeyOut(ORM):
    id: str
    label: str
    provider: str
    model: str
    base_url: str
    key_hint: str
    priority: int
    last_error: str
    last_used_at: datetime | None
    created_at: datetime


class AdminBusinessOut(BaseModel):
    id: str
    name: str
    category: str
    is_paused: bool
    plan: str
    created_at: datetime
    review_count: int
    open_complaints: int
    clients: list[ClientOut]
    ai_keys: int
    qr_url: str
