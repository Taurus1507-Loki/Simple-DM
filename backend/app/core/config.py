"""Application settings, loaded from environment variables / .env.

Every secret has a development-only default so the app boots locally, and
`validate_production()` refuses to start in production with those defaults.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105 - rejected in production by validate_production
# Fernet key used ONLY in development. Generated once; never use in prod.
DEV_FERNET_KEY = "ZGV2LW9ubHkta2V5LWRvLW5vdC11c2UtaW4tcHJvZCE="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "CommentLink"
    log_level: str = "INFO"

    # URLs
    public_app_url: str = "http://localhost:3000"  # Next.js frontend (proxies /api to backend)
    public_api_url: str = "http://localhost:8000"  # Public URL Meta calls for webhooks/OAuth
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database / queue
    database_url: str = "sqlite:///./commentlink.db"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    redis_url: str | None = None  # When set, Celery transport + Redis rate limiter are used
    inline_worker: bool = False  # DEV ONLY: run dispatcher loop inside API process

    # Security
    secret_key: str = DEV_SECRET
    token_encryption_keys: str = DEV_FERNET_KEY  # comma-separated Fernet keys; first encrypts
    session_ttl_hours: int = 24 * 7
    cookie_secure: bool = False
    bootstrap_admin_email: str | None = None  # this email is granted platform-admin on registration

    # Email
    email_mode: Literal["console", "smtp"] = "console"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_from: str = "CommentLink <no-reply@localhost>"

    # Meta / Instagram Login
    meta_mode: Literal["mock", "live"] = "mock"
    meta_app_id: str = ""
    meta_app_secret: str = DEV_SECRET
    meta_verify_token: str = "dev-verify-token"  # noqa: S105 - dev default; set per environment
    meta_api_version: str = "v27.0"
    meta_scopes: str = (
        "instagram_business_basic,instagram_business_manage_comments,instagram_business_manage_messages"
    )
    meta_http_timeout_seconds: float = 15.0
    # Product-side safety ceiling, deliberately below Meta's documented limits.
    meta_max_sends_per_account_per_hour: int = 300
    private_reply_window_days: int = 7

    # Payments
    payments_mode: Literal["mock", "razorpay"] = "mock"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = DEV_SECRET

    # Worker
    worker_poll_interval_seconds: float = 1.0
    job_lease_seconds: int = 120
    job_max_attempts: int = 8
    retention_raw_webhook_days: int = 7
    retention_activity_days: int = 90

    sentry_dsn: str | None = None

    @property
    def is_production(self) -> bool:
        return self.environment in ("staging", "production")

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def validate_production(self) -> None:
        if not self.is_production:
            return
        problems = []
        if self.secret_key == DEV_SECRET:
            problems.append("SECRET_KEY")
        if DEV_FERNET_KEY in self.token_encryption_keys:
            problems.append("TOKEN_ENCRYPTION_KEYS")
        if self.meta_mode == "live" and self.meta_app_secret == DEV_SECRET:
            problems.append("META_APP_SECRET")
        if self.payments_mode == "razorpay" and self.razorpay_webhook_secret == DEV_SECRET:
            problems.append("RAZORPAY_WEBHOOK_SECRET")
        if self.inline_worker:
            problems.append("INLINE_WORKER must be false")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        if self.is_sqlite:
            problems.append("DATABASE_URL must be PostgreSQL")
        if problems:
            raise RuntimeError(f"Insecure production configuration: {', '.join(problems)}")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.validate_production()
    return s
