import uuid

from fastapi import APIRouter, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import CurrentUser
from app.modules.slot.models import AllocationStatus
from app.modules.slot.schemas import (
    AllocationRead,
    InviteCreate,
    InviteCreated,
    InviteRead,
    SlotReserve,
    SlotStatistics,
)
from app.modules.slot.services import SlotService

router = APIRouter()


# ---- Allocation --------------------------------------------------------------------
@router.post("/offers/{offer_id}/reserve", response_model=AllocationRead, status_code=status.HTTP_201_CREATED)
async def reserve_slots(offer_id: uuid.UUID, data: SlotReserve, user: CurrentUser, db: DbSession) -> AllocationRead:
    """Hold slots for the current user. Pay for them through commerce checkout before the hold runs out."""
    allocation = await SlotService(db).reserve(offer_id, user, data.slots, data.invite_token)
    return AllocationRead.model_validate(allocation)


@router.get("/allocations/mine", response_model=Page[AllocationRead])
async def my_allocations(
    user: CurrentUser, db: DbSession, page: PaginationDep, status_filter: AllocationStatus | None = None
) -> Page[AllocationRead]:
    repo = SlotService(db).allocations
    filters = {"user_id": user.id, "status": status_filter}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[AllocationRead.model_validate(a) for a in items], total=await repo.count(**filters), **page.model_dump())


@router.post("/allocations/{allocation_id}/cancel", response_model=AllocationRead)
async def cancel_allocation(allocation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> AllocationRead:
    return AllocationRead.model_validate(await SlotService(db).cancel(allocation_id, user))


@router.get("/offers/{offer_id}/statistics", response_model=SlotStatistics)
async def offer_statistics(offer_id: uuid.UUID, user: CurrentUser, db: DbSession) -> SlotStatistics:
    """Slot fill, buyers, revenue and invite numbers for the selling business."""
    return await SlotService(db).statistics(offer_id, user)


# ---- Invites ---------------------------------------------------------------------------
@router.post("/offers/{offer_id}/invites", response_model=InviteCreated, status_code=status.HTTP_201_CREATED)
async def invite_buyer(offer_id: uuid.UUID, data: InviteCreate, user: CurrentUser, db: DbSession) -> InviteCreated:
    invite, token = await SlotService(db).create_invite(offer_id, data, user)
    return InviteCreated.model_validate({**InviteRead.model_validate(invite).model_dump(), "token": token})


@router.get("/invites/sent", response_model=Page[InviteRead])
async def sent_invites(user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[InviteRead]:
    repo = SlotService(db).invites
    items = await repo.list(offset=page.offset, limit=page.limit, inviter_id=user.id)
    return Page(
        items=[InviteRead.model_validate(i) for i in items], total=await repo.count(inviter_id=user.id), **page.model_dump()
    )


@router.get("/invites/received", response_model=list[InviteRead])
async def received_invites(user: CurrentUser, db: DbSession) -> list[InviteRead]:
    return [InviteRead.model_validate(i) for i in await SlotService(db).invites.received(user.id, user.email)]


@router.post("/invites/{invite_id}/decline", response_model=InviteRead)
async def decline_invite(invite_id: uuid.UUID, user: CurrentUser, db: DbSession) -> InviteRead:
    return InviteRead.model_validate(await SlotService(db).respond_to_invite(invite_id, user, decline=True))


@router.post("/invites/{invite_id}/revoke", response_model=InviteRead)
async def revoke_invite(invite_id: uuid.UUID, user: CurrentUser, db: DbSession) -> InviteRead:
    return InviteRead.model_validate(await SlotService(db).revoke_invite(invite_id, user))
