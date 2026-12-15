"""Offer listing: create, list, edit, publish, pause, close and archive."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.modules.account.models import User
from app.modules.business.dependencies import ANY_ROLE, MANAGE_ROLES, require_business_role
from app.modules.offer.models import EDITABLE_STATUSES, Offer, OfferImage, OfferStatus
from app.modules.offer.repository import OfferImageRepository, OfferRepository
from app.modules.offer.schemas import OfferCreate, OfferDetail, OfferImageCreate, OfferImageRead, OfferUpdate

PUBLIC_STATUSES = (OfferStatus.ACTIVE, OfferStatus.FILLED)

# Allowed status changes: current status -> statuses it may move to.
_TRANSITIONS: dict[OfferStatus, set[OfferStatus]] = {
    OfferStatus.DRAFT: {OfferStatus.ACTIVE, OfferStatus.ARCHIVED},
    OfferStatus.ACTIVE: {OfferStatus.PAUSED, OfferStatus.CLOSED},
    OfferStatus.PAUSED: {OfferStatus.ACTIVE, OfferStatus.CLOSED},
    OfferStatus.FILLED: {OfferStatus.CLOSED},
    OfferStatus.CLOSED: {OfferStatus.ARCHIVED},
    OfferStatus.ARCHIVED: set(),
}


class OfferService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.offers = OfferRepository(session)
        self.images = OfferImageRepository(session)

    async def detail(self, offer: Offer) -> OfferDetail:
        images = await self.images.for_offer(offer.id)
        return OfferDetail.model_validate(offer).model_copy(update={"images": [OfferImageRead.model_validate(i) for i in images]})

    async def get_public(self, offer_id: uuid.UUID) -> Offer:
        offer = await self.offers.get(offer_id)
        if offer is None or offer.status not in PUBLIC_STATUSES:
            raise NotFoundError("Offer not found")
        return offer

    async def get_for_seller(self, offer_id: uuid.UUID, user: User) -> Offer:
        offer = await self.offers.get_or_404(offer_id)
        await require_business_role(self.session, offer.business_id, user, ANY_ROLE)
        return offer

    async def create(self, data: OfferCreate, user: User) -> Offer:
        await require_business_role(self.session, data.business_id, user, ANY_ROLE, require_active=True)
        values = data.model_dump(exclude={"image_urls"})
        offer = await self.offers.create(**values, created_by=user.id)
        for position, url in enumerate(data.image_urls):
            await self.images.create(offer_id=offer.id, url=url, position=position)
        await self.session.commit()
        return offer

    async def update(self, offer_id: uuid.UUID, data: OfferUpdate, user: User) -> Offer:
        offer = await self.offers.get_or_404(offer_id)
        await require_business_role(self.session, offer.business_id, user, ANY_ROLE, require_active=True)
        if offer.status not in EDITABLE_STATUSES:
            raise BadRequestError(f"A {offer.status.value} offer cannot be edited")
        changes = data.model_dump(exclude_unset=True)

        if offer.slots_taken > 0:
            # Buyers already hold slots: the terms they agreed to are fixed.
            locked = {"price_per_slot", "units_per_slot", "unit"} & changes.keys()
            if locked:
                raise BadRequestError(f"Cannot change {', '.join(sorted(locked))} after buyers have taken slots")
        total = changes.get("total_slots", offer.total_slots)
        if total < offer.slots_taken:
            raise BadRequestError(f"total_slots cannot go below the {offer.slots_taken} slots already taken")
        min_slots = changes.get("min_slots_per_buyer", offer.min_slots_per_buyer)
        max_slots = changes.get("max_slots_per_buyer", offer.max_slots_per_buyer)
        if max_slots is not None and max_slots < min_slots:
            raise BadRequestError("max_slots_per_buyer must be at least min_slots_per_buyer")

        offer = await self.offers.update(offer, changes)
        await self.session.commit()
        return offer

    async def change_status(self, offer_id: uuid.UUID, target: OfferStatus, user: User) -> Offer:
        offer = await self.offers.get_or_404(offer_id)
        roles = MANAGE_ROLES if target in (OfferStatus.CLOSED, OfferStatus.ARCHIVED) else ANY_ROLE
        await require_business_role(self.session, offer.business_id, user, roles, require_active=target == OfferStatus.ACTIVE)
        if target not in _TRANSITIONS[offer.status]:
            raise BadRequestError(f"Cannot move an offer from {offer.status.value} to {target.value}")

        now = datetime.now(UTC)
        values: dict[str, object] = {"status": target}
        if target == OfferStatus.ACTIVE:
            if offer.ends_at and offer.ends_at <= now:
                raise BadRequestError("The listing end date has passed; update ends_at first")
            values["published_at"] = offer.published_at or now
        if target == OfferStatus.ARCHIVED:
            values["archived_at"] = now
        offer = await self.offers.update(offer, values)
        await self.session.commit()
        return offer

    async def add_image(self, offer_id: uuid.UUID, data: OfferImageCreate, user: User) -> OfferImage:
        offer = await self.get_for_seller(offer_id, user)
        image = await self.images.create(offer_id=offer.id, url=data.url, position=data.position)
        await self.session.commit()
        return image

    async def remove_image(self, offer_id: uuid.UUID, image_id: uuid.UUID, user: User) -> None:
        await self.get_for_seller(offer_id, user)
        image = await self.images.get(image_id)
        if image is None or image.offer_id != offer_id:
            raise NotFoundError("Image not found")
        await self.images.delete(image)
        await self.session.commit()
