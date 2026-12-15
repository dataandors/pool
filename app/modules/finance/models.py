"""Payments, the ledger, invoices, fee rules and commissions."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    SCHEMA_ACCOUNT,
    SCHEMA_BUSINESS,
    SCHEMA_COMMERCE,
    SCHEMA_CONFIGURATION,
    SCHEMA_FINANCE,
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from app.db.types import DEFAULT_CURRENCY, MONEY, RATE, enum_column
from app.modules.offer.models import DealType


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class LedgerAccount(enum.StrEnum):
    CASH = "cash"  # money held by the platform's payment provider
    SELLER_PAYABLE = "seller_payable"  # owed to a business
    COMMISSION_REVENUE = "commission_revenue"
    FEE_REVENUE = "fee_revenue"
    REFUNDS = "refunds"


class EntryDirection(enum.StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class InvoiceType(enum.StrEnum):
    ORDER = "order"
    SUBSCRIPTION = "subscription"
    PROMO = "promo"
    COMMISSION = "commission"


class InvoiceStatus(enum.StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    PAID = "paid"
    VOID = "void"


class FeeType(enum.StrEnum):
    PERCENTAGE = "percentage"
    FLAT = "flat"


class FeeAppliesTo(enum.StrEnum):
    ORDER_COMMISSION = "order_commission"
    PROMO = "promo"
    SUBSCRIPTION = "subscription"


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = {"schema": SCHEMA_FINANCE}

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.orders.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    payer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    refunded_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0), server_default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_reference: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        enum_column(PaymentStatus), default=PaymentStatus.PENDING, nullable=False, index=True
    )
    failure_reason: Mapped[str | None] = mapped_column(Text)
    provider_payload: Mapped[dict | None] = mapped_column(JSONB)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LedgerEntry(UUIDPrimaryKeyMixin, Base):
    """Double-entry line. Lines sharing a transaction_id always balance."""

    __tablename__ = "ledger_entries"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"), {"schema": SCHEMA_FINANCE})

    transaction_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    account: Mapped[LedgerAccount] = mapped_column(enum_column(LedgerAccount), nullable=False, index=True)
    direction: Mapped[EntryDirection] = mapped_column(enum_column(EntryDirection), nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    reference_type: Mapped[str] = mapped_column(String(50), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Invoice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = {"schema": SCHEMA_FINANCE}

    number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    invoice_type: Mapped[InvoiceType] = mapped_column(enum_column(InvoiceType), nullable=False)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"), index=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    status: Mapped[InvoiceStatus] = mapped_column(
        enum_column(InvoiceStatus), default=InvoiceStatus.ISSUED, nullable=False, index=True
    )
    line_items: Mapped[list | None] = mapped_column(JSONB)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FeeRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """How much the platform charges. The most specific active rule wins
    (category and deal type match beats a general rule)."""

    __tablename__ = "fee_rules"
    __table_args__ = {"schema": SCHEMA_FINANCE}

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    applies_to: Mapped[FeeAppliesTo] = mapped_column(enum_column(FeeAppliesTo), nullable=False, index=True)
    fee_type: Mapped[FeeType] = mapped_column(enum_column(FeeType), nullable=False)
    value: Mapped[Decimal] = mapped_column(RATE, nullable=False)  # 0.0500 = 5% for percentage rules
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_CONFIGURATION}.categories.id", ondelete="CASCADE"))
    deal_type: Mapped[DealType | None] = mapped_column(enum_column(DealType))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class Commission(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "commissions"
    __table_args__ = {"schema": SCHEMA_FINANCE}

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_COMMERCE}.orders.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    fee_rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_FINANCE}.fee_rules.id", ondelete="SET NULL"))
    order_amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    rate: Mapped[Decimal] = mapped_column(RATE, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
