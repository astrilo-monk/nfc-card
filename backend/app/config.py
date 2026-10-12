import os
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_URL = "http://localhost:5173"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"  # development | test | production
    database_url: str = "sqlite:///./dev.db"
    secret_key: str = "dev-only-change-me"
    # Any long random string; Google tokens are encrypted with a key derived from it. Falls back to secret_key.
    token_encryption_key: str = ""

    public_app_url: str = DEV_URL  # where /r/{slug} customer pages live (baked into QR codes)
    # Browser-facing origin of the API (same origin as the app when proxied); used for the OAuth redirect URI.
    api_base_url: str = DEV_URL
    cors_origins: list[str] = Field(default_factory=lambda: [DEV_URL])
    cookie_secure: bool = False
    session_days: int = 14
    # Platform admin login (you). Created/updated on first successful login with these values.
    # In production it only works with a non-default password of 12+ characters.
    admin_username: str = "admin"
    admin_password: str = "admin"
    # Public self-registration. Off: the admin creates every client login.
    allow_signup: bool = False
    # Kill switch for every partner admin, set in the host's dashboard: works even if you can't sign in.
    partners_disabled: bool = False
    # Built frontend to serve from the API (single-service deploys). Empty = API only.
    static_dir: str = ""

    # AI: mock | groq | openai | openai_compatible | anthropic
    ai_provider: str = "mock"
    ai_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = ""  # only for openai_compatible (e.g. https://openrouter.ai/api/v1)
    anthropic_api_key: str = ""
    ai_timeout_seconds: float = 30.0

    # Google Business Profile
    google_client_id: str = ""
    google_client_secret: str = ""
    # Places API (New) key: loads up to 5 existing reviews as soon as a review link is saved. Empty = off.
    google_places_api_key: str = ""

    # Email (password reset). Empty smtp_host = print links to the server log (dev only).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@example.com"

    # Retention (days)
    draft_retention_days: int = 30
    report_retention_days: int = 30
    usage_retention_days: int = 90  # AI usage log and old insight snapshots (each shop's latest is always kept)
    audit_retention_days: int = 365

    @field_validator("partners_disabled", mode="before")
    @classmethod
    def _blank_is_off(cls, v):
        return v.strip() or False if isinstance(v, str) else v  # an empty dashboard field must not crash startup

    @field_validator("admin_username", "admin_password")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()  # values pasted into a hosting dashboard often carry stray spaces/newlines

    @field_validator("database_url")
    @classmethod
    def _psycopg3(cls, v: str) -> str:
        # Hosts like Render/Heroku hand out postgres:// URLs; we use the psycopg (v3) driver.
        v = v.strip()  # pasted values often carry a trailing newline
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @model_validator(mode="after")
    def _render_defaults(self):
        # On Render, default the public URLs to the service's own URL unless set explicitly.
        external = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
        if external:
            if self.public_app_url in ("", DEV_URL):
                self.public_app_url = external
            if self.api_base_url in ("", DEV_URL):
                self.api_base_url = self.public_app_url
            if self.cors_origins in ([], [DEV_URL]):
                self.cors_origins = [self.public_app_url]
        self.public_app_url = self.public_app_url.rstrip("/")
        self.api_base_url = self.api_base_url.rstrip("/")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key == "dev-only-change-me" or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value of 32+ characters in production")
    return s
