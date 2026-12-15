"""Platform configuration: subscription plans and their approval, order
categories, promo period lengths and notification templates."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import SCHEMA_ACCOUNT, SCHEMA_BUSINESS, SCHEMA_CONFIGURATION, Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import DEFAULT_CURRENCY, MONEY, enum_column
from app.modules.account.models import NotificationChannel


class BillingInterval(enum.StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"


class SubscriptionStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class SubscriptionPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscription_plans"
    __table_args__ = {"schema": SCHEMA_CONFIGURATION}

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    fee: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    interval: Mapped[BillingInterval] = mapped_column(enum_column(BillingInterval), nullable=False)
    max_active_offers: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class BusinessSubscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A business's request to subscribe to a plan, waiting for fee approval."""

    __tablename__ = "business_subscriptions"
    __table_args__ = {"schema": SCHEMA_CONFIGURATION}

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA_CONFIGURATION}.subscription_plans.id"), nullable=False)
    status: Mapped[SubscriptionStatus] = mapped_column(
        enum_column(SubscriptionStatus), default=SubscriptionStatus.PENDING, nullable=False
    )
    fee: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Order/offer category; categories can nest through parent_id."""

    __tablename__ = "categories"
    __table_args__ = {"schema": SCHEMA_CONFIGURATION}

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_CONFIGURATION}.categories.id", ondelete="SET NULL"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class PromoPeriod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A promo length sellers can buy, such as 7 days for a set price."""

    __tablename__ = "promo_periods"
    __table_args__ = (UniqueConstraint("days"), {"schema": SCHEMA_CONFIGURATION})

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class NotificationTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Message template; placeholders use {name} syntax."""

    __tablename__ = "notification_templates"
    __table_args__ = (UniqueConstraint("code", "channel"), {"schema": SCHEMA_CONFIGURATION})

    code: Mapped[str] = mapped_column(String(100), nullable=False)
    channel: Mapped[NotificationChannel] = mapped_column(enum_column(NotificationChannel), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
