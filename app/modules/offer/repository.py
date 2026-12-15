import uuid

from sqlalchemy import func, or_, select

from app.common.repository import BaseRepository
from app.modules.offer.models import DealType, Offer, OfferImage, OfferStatus


class OfferRepository(BaseRepository[Offer]):
    model = Offer

    async def get_for_update(self, offer_id: uuid.UUID) -> Offer | None:
        """Lock the offer row so concurrent slot allocations can't oversell it."""
        stmt = select(Offer).where(Offer.id == offer_id).with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search(
        self,
        *,
        query: str | None = None,
        category_id: uuid.UUID | None = None,
        business_id: uuid.UUID | None = None,
        deal_type: DealType | None = None,
        statuses: tuple[OfferStatus, ...] = (OfferStatus.ACTIVE,),
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Offer], int]:
        stmt = select(Offer).where(Offer.status.in_(statuses))
        if query:
            like = f"%{query}%"
            stmt = stmt.where(or_(Offer.title.ilike(like), Offer.description.ilike(like)))
        if category_id:
            stmt = stmt.where(Offer.category_id == category_id)
        if business_id:
            stmt = stmt.where(Offer.business_id == business_id)
        if deal_type:
            stmt = stmt.where(Offer.deal_type == deal_type)
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = await self.session.execute(stmt.order_by(Offer.created_at.desc()).offset(offset).limit(limit))
        return list(rows.scalars().all()), total


class OfferImageRepository(BaseRepository[OfferImage]):
    model = OfferImage

    async def for_offer(self, offer_id: uuid.UUID) -> list[OfferImage]:
        stmt = select(OfferImage).where(OfferImage.offer_id == offer_id).order_by(OfferImage.position)
        return list((await self.session.execute(stmt)).scalars().all())
