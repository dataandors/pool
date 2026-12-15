"""Application settings, loaded from environment variables and `app/.env`.

Every value that differs between environments lives here. Copy
`app/.env.example` to `app/.env` and replace each <placeholder> with the real
value. The file is found by its absolute path, so uvicorn, Alembic and the CLI
read it from any working directory; real environment variables override it.
Settings
without a default must come from the environment: the app refuses to start
while one is missing or still holds a <placeholder>.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import quote_plus

from pydantic import Field, ValidationError, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# app/.env: the directory above this file (app/core -> app).
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

# Matches the markers used in app/.env.example, such as <project-ref> or <database-password>.
_PLACEHOLDER = re.compile(r"<[a-z0-9][a-z0-9-]*>", re.IGNORECASE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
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

    # ---- Supabase project (required; Project Settings -> API) -------------
    SUPABASE_URL: str  # https://<project-ref>.supabase.co
    SUPABASE_ANON_KEY: str
    SUPABASE_SERVICE_ROLE_KEY: str
    # Legacy HS256 JWT secret. Leave empty to verify tokens with the
    # project's asymmetric signing keys (JWKS) instead.
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_JWT_AUDIENCE: str = "authenticated"
    # Private Storage bucket for business documents (create it in Supabase first).
    SUPABASE_STORAGE_BUCKET: str = "business-documents"
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024

    # ---- Database: Supabase connection pooler (Supavisor) ---------------
    # Required unless both DATABASE_URL and MIGRATION_DATABASE_URL are set.
    # Pooler host looks like aws-0-<region>.pooler.supabase.com.
    # Pooler user is "postgres.<project-ref>".
    DB_HOST: str = ""
    DB_USER: str = ""
    DB_PASSWORD: str = ""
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
    PAYMENT_PROVIDER_SECRET_KEY: str = ""  # required once PAYMENT_PROVIDER is not "manual"
    PAYMENT_WEBHOOK_SECRET: str = ""  # signs payment webhooks; required in production
    PAYMENT_CALLBACK_URL: str = "http://localhost:3000/payments/callback"

    # ---- Admin security ---------------------------------------------------
    # When true, admin routes only accept requests from IPs in admin.ip_allowlist.
    ADMIN_IP_ALLOWLIST_ENABLED: bool = True
    # Trust X-Forwarded-For (set true only behind a proxy you control).
    TRUST_FORWARDED_FOR: bool = False

    @field_validator("SUPABASE_URL")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def _check_required_values(self) -> Self:
        problems: list[str] = []

        # Values copied from .env.example but never filled in.
        for name, value in self:
            if isinstance(value, str) and _PLACEHOLDER.search(value):
                problems.append(f"{name} still holds a placeholder ({_PLACEHOLDER.search(value).group()})")

        if not (self.DATABASE_URL and self.MIGRATION_DATABASE_URL):
            for name in ("DB_HOST", "DB_USER", "DB_PASSWORD"):
                if not getattr(self, name):
                    problems.append(f"{name} is required unless DATABASE_URL and MIGRATION_DATABASE_URL are both set")

        # Optional while developing: without it the payment webhook rejects every call.
        if not self.PAYMENT_WEBHOOK_SECRET and self.ENVIRONMENT == "production":
            problems.append("PAYMENT_WEBHOOK_SECRET is required in production")

        if self.PAYMENT_PROVIDER != "manual" and not self.PAYMENT_PROVIDER_SECRET_KEY:
            problems.append("PAYMENT_PROVIDER_SECRET_KEY is required when PAYMENT_PROVIDER is not 'manual'")

        if problems:
            raise ValueError("; ".join(problems))
        return self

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
        return f"{self.SUPABASE_URL}/auth/v1/.well-known/jwks.json"

    @property
    def supabase_issuer(self) -> str:
        return f"{self.SUPABASE_URL}/auth/v1"


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]  # required values come from the environment
    except ValidationError as exc:
        lines: list[str] = []
        for error in exc.errors():
            if error["loc"]:  # a single field: missing or wrong type
                lines.append(f"{error['loc'][0]}: {error['msg']}")
            else:  # problems found by _check_required_values
                lines.extend(error["msg"].removeprefix("Value error, ").split("; "))
        details = "\n".join(f"  - {line}" for line in lines)
        raise RuntimeError(
            f"Invalid configuration. Set these in {ENV_FILE} (copy app/.env.example and replace every <placeholder>):\n{details}"
        ) from None


settings = get_settings()
