"""Checks that need no database: app wiring, auth rejection, token checks and validators.

Run with:  bulk/Scripts/python.exe -m pytest
"""

import hashlib
import hmac
import time
import uuid
from decimal import Decimal

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.db.models import metadata
from app.main import app

client = TestClient(app)
SECRET = "test-secret-with-enough-length-for-hs256!"


@pytest.fixture
def hs256_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", SECRET)
    return SECRET


def make_token(secret: str, **overrides: object) -> str:
    claims = {
        "sub": str(uuid.uuid4()),
        "aud": "authenticated",
        "exp": int(time.time()) + 600,
        "email": "buyer@example.com",
        "role": "authenticated",
        "session_id": str(uuid.uuid4()),
    } | overrides
    return jwt.encode(claims, secret, algorithm="HS256")


# ---- Wiring ----------------------------------------------------------------------
def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_every_module_is_mounted() -> None:
    paths = app.openapi()["paths"]
    for prefix in ("account", "businesses", "promos", "offers", "slots", "commerce", "finance", "configuration", "admin"):
        assert any(p.startswith(f"{settings.API_V1_PREFIX}/{prefix}") for p in paths), prefix


def test_metadata_covers_all_schemas_and_skips_auth_from_migrations() -> None:
    schemas = {t.schema for t in metadata.tables.values()}
    assert {"account", "business", "promo", "offer", "slot", "commerce", "finance", "configuration", "admin"} <= schemas
    assert metadata.tables["auth.users"].info["skip_autogenerate"] is True
    fk_targets = {fk.target_fullname for fk in metadata.tables["account.users"].foreign_keys}
    assert fk_targets == {"auth.users.id"}


# ---- Authentication ------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/api/v1/account/me", "/api/v1/commerce/cart", "/api/v1/businesses/mine"])
def test_protected_routes_need_a_token(path: str) -> None:
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_garbage_token_is_rejected(hs256_secret: str) -> None:
    response = client.get("/api/v1/account/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_valid_token_decodes(hs256_secret: str) -> None:
    user_id = uuid.uuid4()
    payload = decode_access_token(make_token(hs256_secret, sub=str(user_id)))
    assert payload.sub == user_id
    assert payload.email == "buyer@example.com"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"exp": int(time.time()) - 10}, "token_expired"),
        ({"aud": "anon"}, "invalid_token"),
    ],
)
def test_bad_claims_are_rejected(hs256_secret: str, overrides: dict, code: str) -> None:
    with pytest.raises(UnauthorizedError) as exc:
        decode_access_token(make_token(hs256_secret, **overrides))
    assert exc.value.code == code


def test_token_signed_with_another_secret_is_rejected(hs256_secret: str) -> None:
    with pytest.raises(UnauthorizedError):
        decode_access_token(make_token("some-other-secret-that-is-long-enough!!"))


# ---- Validation ------------------------------------------------------------------------
def test_signup_validates_input() -> None:
    response = client.post("/api/v1/account/auth/signup", json={"email": "not-an-email", "password": "short"})
    assert response.status_code == 422


def test_offer_slot_limits_are_checked() -> None:
    from app.modules.offer.schemas import OfferCreate

    base = {
        "business_id": str(uuid.uuid4()),
        "title": "Rice, 50kg bags",
        "deal_type": "bulk",
        "price_per_slot": "1000",
        "total_slots": 10,
    }
    assert OfferCreate(**base).min_slots_per_buyer == 1
    with pytest.raises(ValidationError):
        OfferCreate(**base, min_slots_per_buyer=5, max_slots_per_buyer=2)
    with pytest.raises(ValidationError):
        OfferCreate(**base, min_slots_per_buyer=11)


def test_ip_allowlist_normalises_ranges() -> None:
    from app.modules.admin.schemas import IPAllowlistCreate

    assert IPAllowlistCreate(cidr="203.0.113.7").cidr == "203.0.113.7/32"
    assert IPAllowlistCreate(cidr="10.0.0.5/8").cidr == "10.0.0.0/8"
    with pytest.raises(ValidationError):
        IPAllowlistCreate(cidr="not-an-ip")


def test_invite_needs_a_target() -> None:
    from app.modules.slot.schemas import InviteCreate

    with pytest.raises(ValidationError):
        InviteCreate()


# ---- Finance helpers -----------------------------------------------------------------------
def test_manual_gateway_webhook_signature() -> None:
    from app.modules.finance.gateway import ManualGateway

    body = b'{"reference": "PAY-1", "status": "succeeded"}'
    good = hmac.new(settings.PAYMENT_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    gateway = ManualGateway()
    assert gateway.verify_webhook(body, good)
    assert not gateway.verify_webhook(body, "0" * 64)
    assert not gateway.verify_webhook(body, None)


def test_webhook_rejects_unsigned_calls() -> None:
    response = client.post("/api/v1/finance/payments/webhook", content=b"{}")
    assert response.status_code == 401


def test_money_rounding() -> None:
    from app.modules.finance.services import money

    assert money(Decimal("10.005")) == Decimal("10.01")
    assert money(Decimal("1000") * Decimal("0.0500")) == Decimal("50.00")


def test_user_read_flattens_roles() -> None:
    from datetime import UTC, datetime, timedelta

    from app.modules.account.models import Role, RoleName, User, UserRole, UserStatus
    from app.modules.account.schemas import UserRead

    def grant(name: RoleName, expires_at: datetime | None = None) -> UserRole:
        return UserRole(role=Role(name=name), expires_at=expires_at)

    now = datetime.now(UTC)
    user = User(id=uuid.uuid4(), email="a@example.com", status=UserStatus.ACTIVE, registered_at=now)
    user.roles = [
        grant(RoleName.SELLER_OWNER),
        grant(RoleName.BUYER),
        grant(RoleName.FINANCE, expires_at=now - timedelta(days=1)),  # expired: not held
    ]
    read = UserRead.from_user(user)
    assert read.roles == [RoleName.BUYER, RoleName.SELLER_OWNER]
    assert read.email == "a@example.com"


# ---- Configuration ---------------------------------------------------------------------
def test_settings_reject_placeholders_and_missing_values(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings
    from tests.conftest import TEST_ENV

    for name in TEST_ENV:  # environment variables would hide the file's values
        monkeypatch.delenv(name)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file="app/.env.example")
    message = str(exc.value)
    assert "SUPABASE_URL still holds a placeholder" in message
    assert "DB_PASSWORD still holds a placeholder" in message


def test_settings_need_db_parts_unless_both_urls_are_given(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    for name in ("DB_HOST", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(name)
    with pytest.raises(ValidationError, match="DB_HOST is required"):
        Settings(_env_file=None)

    url = "postgresql+asyncpg://u:p@db:5432/postgres"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", url)
    assert Settings(_env_file=None).database_url == url


def test_settings_strip_trailing_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co/")
    assert Settings(_env_file=None).supabase_issuer == "https://abc.supabase.co/auth/v1"


def test_webhook_refuses_everything_without_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.finance.gateway import ManualGateway

    monkeypatch.setattr(settings, "PAYMENT_WEBHOOK_SECRET", "")
    body = b"{}"
    empty_key_signature = hmac.new(b"", body, hashlib.sha256).hexdigest()
    assert not ManualGateway().verify_webhook(body, empty_key_signature)


def test_webhook_secret_required_only_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.delenv("PAYMENT_WEBHOOK_SECRET")
    assert Settings(_env_file=None).PAYMENT_WEBHOOK_SECRET == ""
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="PAYMENT_WEBHOOK_SECRET is required in production"):
        Settings(_env_file=None)
