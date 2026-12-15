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
    from datetime import UTC, datetime

    from app.modules.account.models import RoleName, User, UserRole, UserStatus
    from app.modules.account.schemas import UserRead

    user = User(id=uuid.uuid4(), email="a@example.com", status=UserStatus.ACTIVE, created_at=datetime.now(UTC))
    user.roles = [UserRole(role=RoleName.SELLER), UserRole(role=RoleName.BUYER)]
    read = UserRead.from_user(user)
    assert read.roles == [RoleName.BUYER, RoleName.SELLER]
    assert read.email == "a@example.com"
