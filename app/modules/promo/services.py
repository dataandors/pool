"""Promo lifecycle: request, review (moderation), extend (roll over), cancel."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.modules.account.models import User
from app.modules.business.dependencies import ANY_ROLE, MANAGE_ROLES, require_business_role
from app.modules.business.models import MemberRole
from app.modules.configuration.models import PromoPeriod
from app.modules.configuration.repository import PromoPeriodRepository
from app.modules.offer.repository import OfferRepository
from app.modules.promo.models import Promo, PromoExtension, PromoStatus
from app.modules.promo.repository import PromoExtensionRepository, PromoRepository
from app.modules.promo.schemas import PromoCreate, PromoModerate, PromoUpdate

_OPEN = (PromoStatus.PENDING_REVIEW, PromoStatus.APPROVED)


class PromoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.promos = PromoRepository(session)
        self.extensions = PromoExtensionRepository(session)

    async def _active_period(self, period_id: uuid.UUID) -> PromoPeriod:
        period = await PromoPeriodRepository(self.session).get(period_id)
        if period is None or not period.is_active:
            raise BadRequestError("Promo period is not available")
        return period

    async def _promo_for_member(self, promo_id: uuid.UUID, user: User, roles: tuple[MemberRole, ...] = ANY_ROLE) -> Promo:
        promo = await self.promos.get_or_404(promo_id)
        await require_business_role(self.session, promo.business_id, user, roles)
        return promo

    async def create(self, data: PromoCreate, user: User) -> Promo:
        await require_business_role(self.session, data.business_id, user, MANAGE_ROLES, require_active=True)
        if data.offer_id:
            offer = await OfferRepository(self.session).get(data.offer_id)
            if offer is None or offer.business_id != data.business_id:
                raise NotFoundError("Offer not found for this business")
        period = await self._active_period(data.period_id)
        starts_at = data.starts_at or datetime.now(UTC)
        promo = await self.promos.create(
            business_id=data.business_id,
            offer_id=data.offer_id,
            period_id=period.id,
            requested_by=user.id,
            placement=data.placement,
            title=data.title,
            body=data.body,
            image_url=data.image_url,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(days=period.days),
            amount=period.price,
            currency=period.currency,
        )
        await self.session.commit()
        return promo

    async def get_for_member(self, promo_id: uuid.UUID, user: User) -> Promo:
        return await self._promo_for_member(promo_id, user)

    async def update(self, promo_id: uuid.UUID, data: PromoUpdate, user: User) -> Promo:
        promo = await self._promo_for_member(promo_id, user, MANAGE_ROLES)
        if promo.status != PromoStatus.PENDING_REVIEW:
            raise BadRequestError("Only promos waiting for review can be edited")
        promo = await self.promos.update(promo, data.model_dump(exclude_unset=True))
        await self.session.commit()
        return promo

    async def extend(self, promo_id: uuid.UUID, period_id: uuid.UUID, user: User) -> PromoExtension:
        """Roll the promo over by another period, from its current end (or now, if it has ended)."""
        promo = await self._promo_for_member(promo_id, user, MANAGE_ROLES)
        if promo.status not in (*_OPEN, PromoStatus.EXPIRED):
            raise BadRequestError(f"A {promo.status.value} promo cannot be extended")
        period = await self._active_period(period_id)
        previous_end = promo.ends_at
        base = max(previous_end, datetime.now(UTC))
        promo.ends_at = base + timedelta(days=period.days)
        promo.amount = promo.amount + period.price
        if promo.status == PromoStatus.EXPIRED:
            # A lapsed promo goes back through moderation before it shows again.
            promo.status = PromoStatus.PENDING_REVIEW
            promo.starts_at = base
        extension = await self.extensions.create(
            promo_id=promo.id,
            period_id=period.id,
            days=period.days,
            amount=period.price,
            previous_ends_at=previous_end,
            new_ends_at=promo.ends_at,
            requested_by=user.id,
        )
        await self.session.commit()
        return extension

    async def cancel(self, promo_id: uuid.UUID, reason: str | None, user: User) -> Promo:
        promo = await self._promo_for_member(promo_id, user, MANAGE_ROLES)
        if promo.status not in _OPEN:
            raise BadRequestError(f"A {promo.status.value} promo cannot be cancelled")
        promo = await self.promos.update(
            promo, {"status": PromoStatus.CANCELLED, "cancelled_at": datetime.now(UTC), "cancel_reason": reason}
        )
        await self.session.commit()
        return promo

    async def moderate(self, promo_id: uuid.UUID, data: PromoModerate, moderator: User) -> Promo:
        promo = await self.promos.get_or_404(promo_id)
        allowed = {
            PromoStatus.PENDING_REVIEW: {PromoStatus.APPROVED, PromoStatus.REJECTED},
            PromoStatus.APPROVED: {PromoStatus.CANCELLED},
        }.get(promo.status, set())
        if data.action not in allowed:
            raise BadRequestError(f"Cannot move a {promo.status.value} promo to {data.action.value}")
        now = datetime.now(UTC)
        values: dict[str, object] = {
            "status": data.action,
            "moderated_by": moderator.id,
            "moderated_at": now,
            "moderation_note": data.note,
        }
        if data.action == PromoStatus.CANCELLED:
            values.update(cancelled_at=now, cancel_reason=data.note)
        promo = await self.promos.update(promo, values)
        await self.session.commit()
        return promo

    async def expire_finished(self) -> int:
        """Mark approved promos whose end date has passed as expired. Run on a schedule."""
        result = await self.session.execute(
            update(Promo)
            .where(Promo.status == PromoStatus.APPROVED, Promo.ends_at <= datetime.now(UTC))
            .values(status=PromoStatus.EXPIRED)
        )
        await self.session.commit()
        return result.rowcount or 0
