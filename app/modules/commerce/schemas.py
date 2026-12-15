import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.common.schemas import ORMModel
from app.modules.commerce.models import (
    DisputeOutcome,
    DisputeStatus,
    OrderStatus,
    PaymentMethodType,
    RefundStatus,
)


# ---- Cart --------------------------------------------------------------------------
class CartItemSet(BaseModel):
    offer_id: uuid.UUID
    slots: int = Field(ge=1)


class CartItemRead(ORMModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    slots: int
    title: str | None = None
    price_per_slot: Decimal | None = None
    line_total: Decimal | None = None
    slots_available: int | None = None


class CartRead(BaseModel):
    id: uuid.UUID
    items: list[CartItemRead]
    total: Decimal


class CheckoutRequest(BaseModel):
    payment_method_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)


# ---- Payment methods --------------------------------------------------------------------
class PaymentMethodCreate(BaseModel):
    method_type: PaymentMethodType
    provider: str = Field(max_length=50)
    provider_token: str = Field(description="Token from the payment gateway's client SDK; never a raw card number")
    label: str | None = Field(default=None, max_length=100)
    brand: str | None = Field(default=None, max_length=30)
    last4: str | None = Field(default=None, pattern=r"^\d{4}$")
    exp_month: int | None = Field(default=None, ge=1, le=12)
    exp_year: int | None = Field(default=None, ge=2000, le=2100)
    is_default: bool = False


class PaymentMethodRead(ORMModel):
    id: uuid.UUID
    method_type: PaymentMethodType
    provider: str
    label: str | None
    brand: str | None
    last4: str | None
    exp_month: int | None
    exp_year: int | None
    is_default: bool
    created_at: datetime


# ---- Orders -------------------------------------------------------------------------------
class OrderItemRead(ORMModel):
    id: uuid.UUID
    offer_id: uuid.UUID | None
    allocation_id: uuid.UUID | None
    title: str
    slots: int
    price_per_slot: Decimal
    amount: Decimal


class OrderRead(ORMModel):
    id: uuid.UUID
    number: str
    buyer_id: uuid.UUID
    business_id: uuid.UUID
    status: OrderStatus
    total_amount: Decimal
    refunded_amount: Decimal
    currency: str
    notes: str | None
    paid_at: datetime | None
    fulfilled_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class OrderDetail(OrderRead):
    items: list[OrderItemRead] = []


class OrderStatusUpdate(BaseModel):
    status: OrderStatus = Field(description="fulfilled or completed")


# ---- Refunds -------------------------------------------------------------------------------
class RefundCreate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, description="Leave out to ask for everything not yet refunded")
    reason: str = Field(min_length=3, max_length=2000)


class RefundReview(BaseModel):
    approve: bool
    note: str | None = None


class RefundRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    requester_id: uuid.UUID
    amount: Decimal
    reason: str
    status: RefundStatus
    review_note: str | None
    reviewed_at: datetime | None
    processed_at: datetime | None
    created_at: datetime


# ---- Disputes ---------------------------------------------------------------------------------
class DisputeCreate(BaseModel):
    reason: str = Field(max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class DisputeMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class DisputeResolve(BaseModel):
    outcome: DisputeOutcome
    resolution: str = Field(max_length=5000)
    refund_amount: Decimal | None = Field(default=None, gt=0)


class DisputeRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    opened_by: uuid.UUID
    reason: str
    description: str | None
    status: DisputeStatus
    outcome: DisputeOutcome | None
    resolution: str | None
    refund_amount: Decimal | None
    resolved_at: datetime | None
    created_at: datetime


class DisputeMessageRead(ORMModel):
    id: uuid.UUID
    dispute_id: uuid.UUID
    author_id: uuid.UUID | None
    body: str
    created_at: datetime
