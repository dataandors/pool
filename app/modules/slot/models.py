"""Slot sharing: buyers take slots of an offer, and invite others to take the rest."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import SCHEMA_ACCOUNT, SCHEMA_OFFER, SCHEMA_SLOT, Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import MONEY, enum_column


class AllocationStatus(enum.StrEnum):
    RESERVED = "reserved"  # held for the buyer until reserved_until, waiting for payment
    CONFIRMED = "confirmed"  # paid
    CANCELLED = "cancelled"
    EXPIRED = "expired"  # reservation ran out before payment


HOLDING_STATUSES = (AllocationStatus.RESERVED, AllocationStatus.CONFIRMED)


class InviteStatus(enum.StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    REVOKED = "revoked"
    EXPIRED = "expired"


class SlotAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "allocations"
    __table_args__ = (
        CheckConstraint("slots > 0", name="slots_positive"),
        # A buyer has at most one unpaid reservation per offer; taking more slots extends it.
        Index(
            "uq_allocations_offer_user_reserved",
            "offer_id",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'reserved'"),
        ),
        {"schema": SCHEMA_SLOT},
    )

    offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    invite_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_SLOT}.invites.id", ondelete="SET NULL"))
    slots: Mapped[int] = mapped_column(Integer, nullable=False)
    price_per_slot: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    status: Mapped[AllocationStatus] = mapped_column(
        enum_column(AllocationStatus), default=AllocationStatus.RESERVED, nullable=False, index=True
    )
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SlotInvite(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "invites"
    __table_args__ = {"schema": SCHEMA_SLOT}

    offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_OFFER}.offers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    inviter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    invitee_email: Mapped[str | None] = mapped_column(String(320), index=True)
    invitee_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # sha256 of the token
    suggested_slots: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[InviteStatus] = mapped_column(enum_column(InviteStatus), default=InviteStatus.PENDING, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
