"""Paid promotions (ads) that sellers buy for a business or an offer."""

import enum
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    SCHEMA_ACCOUNT,
    SCHEMA_BUSINESS,
    SCHEMA_CONFIGURATION,
    SCHEMA_OFFER,
    SCHEMA_PROMO,
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from app.db.types import DEFAULT_CURRENCY, MONEY, enum_column


class PromoStatus(enum.StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class PromoPlacement(enum.StrEnum):
    HOME_BANNER = "home_banner"
    FEATURED = "featured"
    CATEGORY_TOP = "category_top"
    SEARCH_TOP = "search_top"


class Promo(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "promos"
    __table_args__ = {"schema": SCHEMA_PROMO}

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="SET NULL"), index=True)
    period_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_CONFIGURATION}.promo_periods.id", ondelete="SET NULL")
    )
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    placement: Mapped[PromoPlacement] = mapped_column(enum_column(PromoPlacement), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    status: Mapped[PromoStatus] = mapped_column(
        enum_column(PromoStatus), default=PromoStatus.PENDING_REVIEW, nullable=False, index=True
    )
    moderated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    moderation_note: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)

    @property
    def is_live(self) -> bool:
        now = datetime.now(UTC)
        return self.status == PromoStatus.APPROVED and self.starts_at <= now < self.ends_at


class PromoExtension(UUIDPrimaryKeyMixin, Base):
    """One roll-over: the promo's end date moved by a configured period."""

    __tablename__ = "extensions"
    __table_args__ = {"schema": SCHEMA_PROMO}

    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_PROMO}.promos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    period_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_CONFIGURATION}.promo_periods.id", ondelete="SET NULL")
    )
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    previous_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    new_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
