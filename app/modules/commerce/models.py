"""Buyer-side commerce: carts, payment methods, orders, refunds and disputes."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    SCHEMA_ACCOUNT,
    SCHEMA_BUSINESS,
    SCHEMA_COMMERCE,
    SCHEMA_OFFER,
    SCHEMA_SLOT,
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from app.db.types import DEFAULT_CURRENCY, MONEY, enum_column


class PaymentMethodType(enum.StrEnum):
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"
    WALLET = "wallet"
    USSD = "ussd"


class OrderStatus(enum.StrEnum):
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    FULFILLED = "fulfilled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"
    DISPUTED = "disputed"


PAID_STATUSES = frozenset(
    {OrderStatus.PAID, OrderStatus.FULFILLED, OrderStatus.COMPLETED, OrderStatus.PARTIALLY_REFUNDED, OrderStatus.DISPUTED}
)


class RefundStatus(enum.StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSED = "processed"


class DisputeStatus(enum.StrEnum):
    OPEN = "open"
    SELLER_RESPONDED = "seller_responded"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    CLOSED = "closed"


class DisputeOutcome(enum.StrEnum):
    BUYER_FAVOUR = "buyer_favour"
    SELLER_FAVOUR = "seller_favour"
    SPLIT = "split"
    WITHDRAWN = "withdrawn"


class Cart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "carts"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), unique=True, nullable=False
    )


class CartItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "offer_id"),
        CheckConstraint("slots > 0", name="slots_positive"),
        {"schema": SCHEMA_COMMERCE},
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.carts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="CASCADE"), nullable=False)
    slots: Mapped[int] = mapped_column(Integer, nullable=False)


class PaymentMethod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A saved payment method. Only the gateway's token is stored, never card numbers."""

    __tablename__ = "payment_methods"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    method_type: Mapped[PaymentMethodType] = mapped_column(enum_column(PaymentMethodType), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_token: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str | None] = mapped_column(String(100))
    brand: Mapped[str | None] = mapped_column(String(30))
    last4: Mapped[str | None] = mapped_column(String(4))
    exp_month: Mapped[int | None] = mapped_column(SmallInteger)
    exp_year: Mapped[int | None] = mapped_column(SmallInteger)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One order per buyer per business; checkout splits a mixed cart."""

    __tablename__ = "orders"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    payment_method_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.payment_methods.id", ondelete="SET NULL")
    )
    status: Mapped[OrderStatus] = mapped_column(
        enum_column(OrderStatus), default=OrderStatus.PENDING_PAYMENT, nullable=False, index=True
    )
    total_amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    refunded_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0), server_default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="SET NULL"))
    allocation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_SLOT}.allocations.id", ondelete="SET NULL"), unique=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # copied from the offer at checkout
    slots: Mapped[int] = mapped_column(Integer, nullable=False)
    price_per_slot: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RefundRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "refund_requests"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"), {"schema": SCHEMA_COMMERCE})

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[RefundStatus] = mapped_column(
        enum_column(RefundStatus), default=RefundStatus.REQUESTED, nullable=False, index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Dispute(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "disputes"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    opened_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DisputeStatus] = mapped_column(
        enum_column(DisputeStatus), default=DisputeStatus.OPEN, nullable=False, index=True
    )
    order_status_before: Mapped[OrderStatus] = mapped_column(enum_column(OrderStatus), nullable=False)
    outcome: Mapped[DisputeOutcome | None] = mapped_column(enum_column(DisputeOutcome))
    resolution: Mapped[str | None] = mapped_column(Text)
    refund_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DisputeMessage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "dispute_messages"
    __table_args__ = {"schema": SCHEMA_COMMERCE}

    dispute_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.disputes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
