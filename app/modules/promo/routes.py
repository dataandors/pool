import uuid

from fastapi import APIRouter, Query, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import CurrentUser, ModeratorUser
from app.modules.business.dependencies import require_business_role
from app.modules.promo.models import PromoPlacement, PromoStatus
from app.modules.promo.schemas import (
    PromoCancel,
    PromoCreate,
    PromoExtend,
    PromoExtensionRead,
    PromoModerate,
    PromoRead,
    PromoUpdate,
)
from app.modules.promo.services import PromoService

router = APIRouter()


@router.get("/live", response_model=list[PromoRead])
async def live_promos(
    db: DbSession, placement: PromoPlacement | None = None, limit: int = Query(default=20, ge=1, le=100)
) -> list[PromoRead]:
    """Promos showing right now; what the storefront displays."""
    return [PromoRead.model_validate(p) for p in await PromoService(db).promos.live(placement, limit)]


@router.post("", response_model=PromoRead, status_code=status.HTTP_201_CREATED)
async def request_promo(data: PromoCreate, user: CurrentUser, db: DbSession) -> PromoRead:
    return PromoRead.model_validate(await PromoService(db).create(data, user))


@router.get("/business/{business_id}", response_model=Page[PromoRead])
async def business_promos(
    business_id: uuid.UUID, user: CurrentUser, db: DbSession, page: PaginationDep, status_filter: PromoStatus | None = None
) -> Page[PromoRead]:
    await require_business_role(db, business_id, user)
    repo = PromoService(db).promos
    filters = {"business_id": business_id, "status": status_filter}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[PromoRead.model_validate(p) for p in items], total=await repo.count(**filters), **page.model_dump())


@router.get("/moderation", response_model=Page[PromoRead])
async def moderation_queue(
    _: ModeratorUser, db: DbSession, page: PaginationDep, status_filter: PromoStatus = PromoStatus.PENDING_REVIEW
) -> Page[PromoRead]:
    repo = PromoService(db).promos
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    return Page(
        items=[PromoRead.model_validate(p) for p in items], total=await repo.count(status=status_filter), **page.model_dump()
    )


@router.get("/{promo_id}", response_model=PromoRead)
async def get_promo(promo_id: uuid.UUID, user: CurrentUser, db: DbSession) -> PromoRead:
    return PromoRead.model_validate(await PromoService(db).get_for_member(promo_id, user))


@router.patch("/{promo_id}", response_model=PromoRead)
async def update_promo(promo_id: uuid.UUID, data: PromoUpdate, user: CurrentUser, db: DbSession) -> PromoRead:
    return PromoRead.model_validate(await PromoService(db).update(promo_id, data, user))


@router.post("/{promo_id}/extend", response_model=PromoExtensionRead, status_code=status.HTTP_201_CREATED)
async def extend_promo(promo_id: uuid.UUID, data: PromoExtend, user: CurrentUser, db: DbSession) -> PromoExtensionRead:
    return PromoExtensionRead.model_validate(await PromoService(db).extend(promo_id, data.period_id, user))


@router.get("/{promo_id}/extensions", response_model=list[PromoExtensionRead])
async def list_extensions(promo_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[PromoExtensionRead]:
    service = PromoService(db)
    await service.get_for_member(promo_id, user)
    return [PromoExtensionRead.model_validate(e) for e in await service.extensions.list(promo_id=promo_id, limit=200)]


@router.post("/{promo_id}/cancel", response_model=PromoRead)
async def cancel_promo(promo_id: uuid.UUID, data: PromoCancel, user: CurrentUser, db: DbSession) -> PromoRead:
    return PromoRead.model_validate(await PromoService(db).cancel(promo_id, data.reason, user))


@router.post("/{promo_id}/moderate", response_model=PromoRead)
async def moderate_promo(promo_id: uuid.UUID, data: PromoModerate, moderator: ModeratorUser, db: DbSession) -> PromoRead:
    return PromoRead.model_validate(await PromoService(db).moderate(promo_id, data, moderator))
