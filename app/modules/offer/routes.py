import uuid

from fastapi import APIRouter, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import CurrentUser
from app.modules.business.dependencies import require_business_role
from app.modules.offer.models import DealType, OfferStatus
from app.modules.offer.schemas import OfferCreate, OfferDetail, OfferImageCreate, OfferImageRead, OfferRead, OfferUpdate
from app.modules.offer.services import PUBLIC_STATUSES, OfferService

router = APIRouter()


# ---- Public listing ---------------------------------------------------------------
@router.get("", response_model=Page[OfferRead])
async def list_offers(
    db: DbSession,
    page: PaginationDep,
    q: str | None = None,
    category_id: uuid.UUID | None = None,
    business_id: uuid.UUID | None = None,
    deal_type: DealType | None = None,
) -> Page[OfferRead]:
    items, total = await OfferService(db).offers.search(
        query=q,
        category_id=category_id,
        business_id=business_id,
        deal_type=deal_type,
        statuses=PUBLIC_STATUSES,
        offset=page.offset,
        limit=page.limit,
    )
    return Page(items=[OfferRead.model_validate(o) for o in items], total=total, **page.model_dump())


@router.get("/{offer_id}", response_model=OfferDetail)
async def get_offer(offer_id: uuid.UUID, db: DbSession) -> OfferDetail:
    service = OfferService(db)
    return await service.detail(await service.get_public(offer_id))


# ---- Seller management ----------------------------------------------------------------
@router.get("/business/{business_id}", response_model=Page[OfferRead])
async def list_business_offers(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: PaginationDep,
    status_filter: OfferStatus | None = None,
) -> Page[OfferRead]:
    """All of a business's offers in any status, for its members."""
    await require_business_role(db, business_id, user)
    statuses = (status_filter,) if status_filter else tuple(OfferStatus)
    items, total = await OfferService(db).offers.search(
        business_id=business_id, statuses=statuses, offset=page.offset, limit=page.limit
    )
    return Page(items=[OfferRead.model_validate(o) for o in items], total=total, **page.model_dump())


@router.post("", response_model=OfferRead, status_code=status.HTTP_201_CREATED)
async def create_offer(data: OfferCreate, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).create(data, user))


@router.patch("/{offer_id}", response_model=OfferRead)
async def update_offer(offer_id: uuid.UUID, data: OfferUpdate, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).update(offer_id, data, user))


@router.post("/{offer_id}/publish", response_model=OfferRead)
async def publish_offer(offer_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).change_status(offer_id, OfferStatus.ACTIVE, user))


@router.post("/{offer_id}/pause", response_model=OfferRead)
async def pause_offer(offer_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).change_status(offer_id, OfferStatus.PAUSED, user))


@router.post("/{offer_id}/close", response_model=OfferRead)
async def close_offer(offer_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).change_status(offer_id, OfferStatus.CLOSED, user))


@router.post("/{offer_id}/archive", response_model=OfferRead)
async def archive_offer(offer_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OfferRead:
    return OfferRead.model_validate(await OfferService(db).change_status(offer_id, OfferStatus.ARCHIVED, user))


@router.post("/{offer_id}/images", response_model=OfferImageRead, status_code=status.HTTP_201_CREATED)
async def add_image(offer_id: uuid.UUID, data: OfferImageCreate, user: CurrentUser, db: DbSession) -> OfferImageRead:
    return OfferImageRead.model_validate(await OfferService(db).add_image(offer_id, data, user))


@router.delete("/{offer_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_image(offer_id: uuid.UUID, image_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await OfferService(db).remove_image(offer_id, image_id, user)
