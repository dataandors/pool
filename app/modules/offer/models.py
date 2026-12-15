"""Offers: products a seller lists for bulk (shared slots) or solo buying.

An offer is split into slots. For a bulk deal, buyers each take some slots
and share the lot; for a solo deal, one slot is one unit bought outright.
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    SCHEMA_ACCOUNT,
    SCHEMA_BUSINESS,
    SCHEMA_CONFIGURATION,
    SCHEMA_OFFER,
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from app.db.types import DEFAULT_CURRENCY, MONEY, enum_column


class DealType(enum.StrEnum):
    BULK = "bulk"
    SOLO = "solo"


class OfferStatus(enum.StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    FILLED = "filled"
    CLOSED = "closed"
    ARCHIVED = "archived"


EDITABLE_STATUSES = frozenset({OfferStatus.DRAFT, OfferStatus.ACTIVE, OfferStatus.PAUSED})


class Offer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        CheckConstraint("total_slots > 0", name="total_slots_positive"),
        CheckConstraint("slots_taken >= 0 AND slots_taken <= total_slots", name="slots_taken_in_range"),
        CheckConstraint("min_slots_per_buyer >= 1", name="min_slots_positive"),
        {"schema": SCHEMA_OFFER},
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_BUSINESS}.businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_CONFIGURATION}.categories.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    deal_type: Mapped[DealType] = mapped_column(enum_column(DealType), nullable=False, index=True)
    status: Mapped[OfferStatus] = mapped_column(enum_column(OfferStatus), default=OfferStatus.DRAFT, nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(50), nullable=False, default="unit")
    units_per_slot: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal(1))
    price_per_slot: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY, nullable=False)
    total_slots: Mapped[int] = mapped_column(Integer, nullable=False)
    slots_taken: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    min_slots_per_buyer: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    max_slots_per_buyer: Mapped[int | None] = mapped_column(Integer)
    location: Mapped[str | None] = mapped_column(String(200))
    delivery_info: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def slots_available(self) -> int:
        return self.total_slots - self.slots_taken


class OfferImage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "images"
    __table_args__ = {"schema": SCHEMA_OFFER}

    offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
