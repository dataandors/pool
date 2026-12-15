"""Slot allocation and sharing.

Every change to the slots taken on an offer locks the offer row first
(SELECT ... FOR UPDATE), so two buyers can't take the same last slot.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.modules.account.models import User
from app.modules.business.dependencies import is_admin, require_business_role
from app.modules.business.repository import BusinessMemberRepository
from app.modules.offer.models import Offer, OfferStatus
from app.modules.offer.repository import OfferRepository
from app.modules.slot.models import (
    AllocationStatus,
    InviteStatus,
    SlotAllocation,
    SlotInvite,
)
from app.modules.slot.repository import AllocationRepository, InviteRepository
from app.modules.slot.schemas import InviteCreate, SlotStatistics


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SlotService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.offers = OfferRepository(session)
        self.allocations = AllocationRepository(session)
        self.invites = InviteRepository(session)

    # ---- Allocation ------------------------------------------------------------
    async def reserve(
        self, offer_id: uuid.UUID, user: User, slots: int, invite_token: str | None = None, *, commit: bool = True
    ) -> SlotAllocation:
        """Hold `slots` of an offer for `user` until payment or until the hold runs out."""
        offer = await self.offers.get_for_update(offer_id)
        if offer is None:
            raise NotFoundError("Offer not found")
        now = datetime.now(UTC)
        self._check_open(offer, now)
        if await BusinessMemberRepository(self.session).get_by(business_id=offer.business_id, user_id=user.id):
            raise ForbiddenError("Members of the selling business cannot buy its offers")
        if slots > offer.slots_available:
            raise ConflictError(f"Only {offer.slots_available} slots are left", code="not_enough_slots")

        held = await self.allocations.slots_held(offer.id, user.id)
        if held + slots < offer.min_slots_per_buyer:
            raise BadRequestError(f"Take at least {offer.min_slots_per_buyer} slots")
        if offer.max_slots_per_buyer is not None and held + slots > offer.max_slots_per_buyer:
            raise BadRequestError(f"A buyer can hold at most {offer.max_slots_per_buyer} slots")

        invite = await self._accept_invite(invite_token, offer, user, now) if invite_token else None
        hold_until = now + timedelta(minutes=settings.SLOT_RESERVATION_MINUTES)

        allocation = await self.allocations.get_by(offer_id=offer.id, user_id=user.id, status=AllocationStatus.RESERVED)
        if allocation is not None:
            allocation.slots += slots
            allocation.amount = offer.price_per_slot * allocation.slots
            allocation.reserved_until = hold_until
            await self.allocations.flush()
        else:
            allocation = await self.allocations.create(
                offer_id=offer.id,
                user_id=user.id,
                invite_id=invite.id if invite else None,
                slots=slots,
                price_per_slot=offer.price_per_slot,
                amount=offer.price_per_slot * slots,
                reserved_until=hold_until,
            )

        offer.slots_taken += slots
        if offer.slots_available == 0:
            offer.status = OfferStatus.FILLED
        await self.offers.flush()
        if commit:
            await self.session.commit()
        return allocation

    async def cancel(self, allocation_id: uuid.UUID, user: User) -> SlotAllocation:
        allocation = await self.allocations.get_for_update(allocation_id)
        if allocation is None or (allocation.user_id != user.id and not is_admin(user)):
            raise NotFoundError("Allocation not found")
        if allocation.status != AllocationStatus.RESERVED:
            raise BadRequestError("Only unpaid reservations can be cancelled; request a refund for paid slots")
        await self._release(allocation, AllocationStatus.CANCELLED)
        await self.session.commit()
        return allocation

    async def confirm(self, allocation_ids: list[uuid.UUID]) -> None:
        """Mark reservations as paid. Called by finance when a payment succeeds; does not commit."""
        now = datetime.now(UTC)
        for allocation_id in allocation_ids:
            allocation = await self.allocations.get_for_update(allocation_id)
            if allocation is None:
                raise NotFoundError("Allocation not found")
            if allocation.status == AllocationStatus.CONFIRMED:
                continue
            if allocation.status != AllocationStatus.RESERVED:
                raise ConflictError(
                    f"Allocation {allocation.id} is {allocation.status.value}; its slots were released",
                    code="allocation_released",
                )
            allocation.status = AllocationStatus.CONFIRMED
            allocation.confirmed_at = now
            allocation.reserved_until = None
        await self.allocations.flush()

    async def release_reserved(self, allocation_id: uuid.UUID) -> None:
        """Give back an unpaid reservation, e.g. when its order is cancelled. Does not commit."""
        allocation = await self.allocations.get_for_update(allocation_id)
        if allocation is not None and allocation.status == AllocationStatus.RESERVED:
            await self._release(allocation, AllocationStatus.CANCELLED)

    async def release_paid(self, allocation_id: uuid.UUID) -> None:
        """Give confirmed slots back after a refund. Does not commit."""
        allocation = await self.allocations.get_for_update(allocation_id)
        if allocation is not None and allocation.status == AllocationStatus.CONFIRMED:
            await self._release(allocation, AllocationStatus.CANCELLED)

    async def expire_reservations(self) -> int:
        """Release unpaid reservations whose hold has run out. Run on a schedule."""
        expired = await self.allocations.expired_reservations(datetime.now(UTC))
        for allocation in expired:
            await self._release(allocation, AllocationStatus.EXPIRED)
        await self.session.commit()
        return len(expired)

    async def _release(self, allocation: SlotAllocation, final_status: AllocationStatus) -> None:
        offer = await self.offers.get_for_update(allocation.offer_id)
        if offer is not None:
            offer.slots_taken = max(0, offer.slots_taken - allocation.slots)
            if offer.status == OfferStatus.FILLED and offer.slots_available > 0:
                offer.status = OfferStatus.ACTIVE
        allocation.status = final_status
        allocation.cancelled_at = datetime.now(UTC)
        allocation.reserved_until = None
        await self.allocations.flush()

    @staticmethod
    def _check_open(offer: Offer, now: datetime) -> None:
        if offer.status != OfferStatus.ACTIVE:
            raise BadRequestError(f"Offer is {offer.status.value}", code="offer_not_open")
        if offer.starts_at and offer.starts_at > now:
            raise BadRequestError("Offer has not opened yet", code="offer_not_open")
        if offer.ends_at and offer.ends_at <= now:
            raise BadRequestError("Offer has ended", code="offer_not_open")

    # ---- Invites ---------------------------------------------------------------------
    async def create_invite(self, offer_id: uuid.UUID, data: InviteCreate, user: User) -> tuple[SlotInvite, str]:
        offer = await self.offers.get_or_404(offer_id)
        self._check_open(offer, datetime.now(UTC))
        is_member = await BusinessMemberRepository(self.session).get_by(business_id=offer.business_id, user_id=user.id)
        if not is_member and await self.allocations.slots_held(offer.id, user.id) == 0:
            raise ForbiddenError("Take slots in this offer before inviting others to share it")
        if data.suggested_slots and data.suggested_slots > offer.slots_available:
            raise BadRequestError(f"Only {offer.slots_available} slots are left")

        token = secrets.token_urlsafe(32)
        invite = await self.invites.create(
            offer_id=offer.id,
            inviter_id=user.id,
            invitee_email=str(data.invitee_email) if data.invitee_email else None,
            invitee_user_id=data.invitee_user_id,
            token_hash=hash_token(token),
            suggested_slots=data.suggested_slots,
            message=data.message,
            expires_at=datetime.now(UTC) + timedelta(days=settings.SLOT_INVITE_DAYS),
        )
        await self.session.commit()
        return invite, token

    async def respond_to_invite(self, invite_id: uuid.UUID, user: User, decline: bool = True) -> SlotInvite:
        invite = await self.invites.get_or_404(invite_id)
        if not self._is_invitee(invite, user):
            raise NotFoundError("Invite not found")
        if invite.status != InviteStatus.PENDING:
            raise BadRequestError(f"Invite is {invite.status.value}")
        invite.status = InviteStatus.DECLINED if decline else InviteStatus.ACCEPTED
        invite.responded_at = datetime.now(UTC)
        await self.session.commit()
        return invite

    async def revoke_invite(self, invite_id: uuid.UUID, user: User) -> SlotInvite:
        invite = await self.invites.get_or_404(invite_id)
        if invite.inviter_id != user.id and not is_admin(user):
            raise NotFoundError("Invite not found")
        if invite.status != InviteStatus.PENDING:
            raise BadRequestError(f"Invite is {invite.status.value}")
        invite.status = InviteStatus.REVOKED
        await self.session.commit()
        return invite

    async def _accept_invite(self, token: str, offer: Offer, user: User, now: datetime) -> SlotInvite:
        invite = await self.invites.get_by(token_hash=hash_token(token))
        if invite is None or invite.offer_id != offer.id or not self._is_invitee(invite, user, allow_open=True):
            raise BadRequestError("Invite is not valid for this offer", code="invalid_invite")
        if invite.status != InviteStatus.PENDING:
            raise BadRequestError(f"Invite is {invite.status.value}", code="invalid_invite")
        if invite.expires_at <= now:
            invite.status = InviteStatus.EXPIRED
            raise BadRequestError("Invite has expired", code="invalid_invite")
        invite.status = InviteStatus.ACCEPTED
        invite.responded_at = now
        if invite.invitee_user_id is None:
            invite.invitee_user_id = user.id
        return invite

    @staticmethod
    def _is_invitee(invite: SlotInvite, user: User, allow_open: bool = False) -> bool:
        if invite.invitee_user_id is not None:
            return invite.invitee_user_id == user.id
        if invite.invitee_email:
            return bool(user.email) and invite.invitee_email.lower() == user.email.lower()
        return allow_open

    # ---- Statistics ----------------------------------------------------------------------
    async def statistics(self, offer_id: uuid.UUID, user: User) -> SlotStatistics:
        offer = await self.offers.get_or_404(offer_id)
        await require_business_role(self.session, offer.business_id, user)
        totals = await self.allocations.offer_totals(offer.id)
        reserved = totals.get(AllocationStatus.RESERVED, (0, Decimal(0), 0))
        confirmed = totals.get(AllocationStatus.CONFIRMED, (0, Decimal(0), 0))
        sent, accepted = await self.invites.counts(offer.id)
        return SlotStatistics(
            offer_id=offer.id,
            total_slots=offer.total_slots,
            slots_reserved=reserved[0],
            slots_confirmed=confirmed[0],
            slots_available=offer.slots_available,
            fill_rate=round(offer.slots_taken / offer.total_slots, 4),
            buyers=await self.allocations.buyer_count(offer.id),
            confirmed_revenue=confirmed[1],
            pending_revenue=reserved[1],
            invites_sent=sent,
            invites_accepted=accepted,
        )
