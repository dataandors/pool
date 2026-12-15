"""Application settings, loaded from environment variables and `.env`.

Every value that differs between environments lives here. Copy `.env.example`
to `.env` and fill in the placeholders.
"""

from functools import lru_cache
from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Application ---------------------------------------------------
    APP_NAME: str = "Bulkito API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["local", "development", "staging", "production"] = "local"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # ---- Supabase project ----------------------------------------------
    SUPABASE_URL: str = "https://<project-ref>.supabase.co"
    SUPABASE_ANON_KEY: str = "<supabase-anon-key>"
    SUPABASE_SERVICE_ROLE_KEY: str = "<supabase-service-role-key>"
    # Legacy HS256 JWT secret. Leave empty to verify tokens with the
    # project's asymmetric signing keys (JWKS) instead.
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_JWT_AUDIENCE: str = "authenticated"
    # Private Storage bucket for business documents (create it in Supabase first).
    SUPABASE_STORAGE_BUCKET: str = "business-documents"
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024

    # ---- Database: Supabase connection pooler (Supavisor) ---------------
    # Pooler host looks like aws-0-<region>.pooler.supabase.com.
    # Pooler user is "postgres.<project-ref>".
    DB_HOST: str = "aws-0-<region>.pooler.supabase.com"
    DB_USER: str = "postgres.<project-ref>"
    DB_PASSWORD: str = "<database-password>"
    DB_NAME: str = "postgres"
    # "transaction" -> port 6543 (best for the API: many short connections).
    # "session"     -> port 5432 (needed for migrations and long sessions).
    DB_POOL_MODE: Literal["transaction", "session"] = "transaction"
    DB_PORT_TRANSACTION: int = 6543
    DB_PORT_SESSION: int = 5432
    DB_SSL_MODE: Literal["require", "verify-full", "disable"] = "require"

    # SQLAlchemy client-side pool (only used in session mode; transaction
    # mode hands pooling to Supavisor and uses NullPool).
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_ECHO: bool = False

    # Optional full URL overrides. When set they win over the parts above.
    DATABASE_URL: str = ""
    MIGRATION_DATABASE_URL: str = ""

    # ---- Business rules ---------------------------------------------------
    SLOT_RESERVATION_MINUTES: int = 30  # unpaid slot reservations are released after this
    SLOT_INVITE_DAYS: int = 7
    PLATFORM_COMMISSION_RATE: float = 0.05  # used when no fee rule matches

    # ---- Payment gateway ----------------------------------------------------
    # "manual" records payments and expects a webhook or finance staff to
    # confirm them. Add a real provider in app/modules/finance/gateway.py.
    PAYMENT_PROVIDER: str = "manual"
    PAYMENT_PROVIDER_SECRET_KEY: str = "<payment-provider-secret-key>"
    PAYMENT_WEBHOOK_SECRET: str = "<payment-webhook-secret>"
    PAYMENT_CALLBACK_URL: str = "http://localhost:3000/payments/callback"

    # ---- Admin security ---------------------------------------------------
    # When true, admin routes only accept requests from IPs in admin.ip_allowlist.
    ADMIN_IP_ALLOWLIST_ENABLED: bool = True
    # Trust X-Forwarded-For (set true only behind a proxy you control).
    TRUST_FORWARDED_FOR: bool = False

    def _build_url(self, port: int) -> str:
        return (
            f"postgresql+asyncpg://{quote_plus(self.DB_USER)}:{quote_plus(self.DB_PASSWORD)}@{self.DB_HOST}:{port}/{self.DB_NAME}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """URL the running API connects with."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        port = self.DB_PORT_TRANSACTION if self.DB_POOL_MODE == "transaction" else self.DB_PORT_SESSION
        return self._build_url(port)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def migration_database_url(self) -> str:
        """URL Alembic connects with: always session mode, since DDL needs a stable session."""
        return self.MIGRATION_DATABASE_URL or self._build_url(self.DB_PORT_SESSION)

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"

    @property
    def supabase_issuer(self) -> str:
        return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
