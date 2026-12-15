"""Payment gateway interface.

The platform has not chosen a payment provider yet. `ManualGateway` keeps the
flow working end to end: it hands out a reference, and the payment is
confirmed by a signed webhook or by finance staff. To add a provider, write a
class with the same methods and return it from `get_gateway`.
"""

import hashlib
import hmac
import uuid
from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel

from app.core.config import settings


class CheckoutSession(BaseModel):
    reference: str
    checkout_url: str | None = None


class WebhookEvent(BaseModel):
    """Provider-neutral webhook body. Map your provider's payload onto this."""

    reference: str
    status: str  # "succeeded" or "failed"
    reason: str | None = None


class PaymentGateway(Protocol):
    name: str

    async def create_checkout(
        self, *, amount: Decimal, currency: str, email: str | None, order_number: str
    ) -> CheckoutSession: ...

    async def refund(self, *, reference: str, amount: Decimal) -> None: ...

    def verify_webhook(self, body: bytes, signature: str | None) -> bool: ...


class ManualGateway:
    name = "manual"

    async def create_checkout(self, *, amount: Decimal, currency: str, email: str | None, order_number: str) -> CheckoutSession:
        return CheckoutSession(reference=f"PAY-{order_number}-{uuid.uuid4().hex[:8].upper()}")

    async def refund(self, *, reference: str, amount: Decimal) -> None:
        # Money is returned outside the system; the ledger still records it.
        return None

    def verify_webhook(self, body: bytes, signature: str | None) -> bool:
        """Expect a hex HMAC-SHA256 of the raw body, keyed with PAYMENT_WEBHOOK_SECRET."""
        # No secret configured: refuse everything rather than accept an empty-key signature.
        if not signature or not settings.PAYMENT_WEBHOOK_SECRET:
            return False
        expected = hmac.new(settings.PAYMENT_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)


def get_gateway() -> PaymentGateway:
    if settings.PAYMENT_PROVIDER == "manual":
        return ManualGateway()
    raise RuntimeError(f"Payment provider '{settings.PAYMENT_PROVIDER}' is not implemented")
