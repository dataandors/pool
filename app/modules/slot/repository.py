import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_, select

from app.common.repository import BaseRepository
from app.modules.slot.models import HOLDING_STATUSES, AllocationStatus, InviteStatus, SlotAllocation, SlotInvite


class AllocationRepository(BaseRepository[SlotAllocation]):
    model = SlotAllocation

    async def get_for_update(self, allocation_id: uuid.UUID) -> SlotAllocation | None:
        stmt = select(SlotAllocation).where(SlotAllocation.id == allocation_id).with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def slots_held(self, offer_id: uuid.UUID, user_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.sum(SlotAllocation.slots), 0)).where(
            SlotAllocation.offer_id == offer_id,
            SlotAllocation.user_id == user_id,
            SlotAllocation.status.in_(HOLDING_STATUSES),
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def expired_reservations(self, now: datetime, limit: int = 500) -> list[SlotAllocation]:
        stmt = (
            select(SlotAllocation)
            .where(SlotAllocation.status == AllocationStatus.RESERVED, SlotAllocation.reserved_until < now)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def offer_totals(self, offer_id: uuid.UUID) -> dict[AllocationStatus, tuple[int, Decimal, int]]:
        """Per status: (slots, amount, distinct buyers)."""
        stmt = (
            select(
                SlotAllocation.status,
                func.coalesce(func.sum(SlotAllocation.slots), 0),
                func.coalesce(func.sum(SlotAllocation.amount), 0),
                func.count(func.distinct(SlotAllocation.user_id)),
            )
            .where(SlotAllocation.offer_id == offer_id)
            .group_by(SlotAllocation.status)
        )
        rows = (await self.session.execute(stmt)).all()
        return {row[0]: (int(row[1]), Decimal(row[2]), int(row[3])) for row in rows}

    async def buyer_count(self, offer_id: uuid.UUID) -> int:
        stmt = select(func.count(func.distinct(SlotAllocation.user_id))).where(
            SlotAllocation.offer_id == offer_id, SlotAllocation.status.in_(HOLDING_STATUSES)
        )
        return int((await self.session.execute(stmt)).scalar_one())


class InviteRepository(BaseRepository[SlotInvite]):
    model = SlotInvite

    async def received(self, user_id: uuid.UUID, email: str | None) -> list[SlotInvite]:
        target = SlotInvite.invitee_user_id == user_id
        if email:
            target = or_(target, func.lower(SlotInvite.invitee_email) == email.lower())
        stmt = select(SlotInvite).where(target, SlotInvite.status == InviteStatus.PENDING).order_by(SlotInvite.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def counts(self, offer_id: uuid.UUID) -> tuple[int, int]:
        stmt = select(
            func.count(),
            func.count().filter(SlotInvite.status == InviteStatus.ACCEPTED),
        ).where(SlotInvite.offer_id == offer_id)
        sent, accepted = (await self.session.execute(stmt)).one()
        return int(sent), int(accepted)
