import uuid

from fastapi import APIRouter, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import CurrentUser, ModeratorUser
from app.modules.business.dependencies import require_business_role
from app.modules.commerce.models import DisputeStatus, OrderStatus, RefundStatus
from app.modules.commerce.schemas import (
    CartItemSet,
    CartRead,
    CheckoutRequest,
    DisputeCreate,
    DisputeMessageCreate,
    DisputeMessageRead,
    DisputeRead,
    DisputeResolve,
    OrderDetail,
    OrderRead,
    OrderStatusUpdate,
    PaymentMethodCreate,
    PaymentMethodRead,
    RefundCreate,
    RefundRead,
    RefundReview,
)
from app.modules.commerce.services import CommerceService

router = APIRouter()


# ---- Cart --------------------------------------------------------------------------------
@router.get("/cart", response_model=CartRead)
async def view_cart(user: CurrentUser, db: DbSession) -> CartRead:
    return await CommerceService(db).view_cart(user)


@router.put("/cart/items", response_model=CartRead)
async def set_cart_item(data: CartItemSet, user: CurrentUser, db: DbSession) -> CartRead:
    """Add an offer to the cart, or change how many slots of it the cart holds."""
    return await CommerceService(db).set_cart_item(user, data.offer_id, data.slots)


@router.delete("/cart/items/{item_id}", response_model=CartRead)
async def remove_cart_item(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CartRead:
    return await CommerceService(db).remove_cart_item(user, item_id)


@router.delete("/cart", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(user: CurrentUser, db: DbSession) -> None:
    await CommerceService(db).clear_cart(user)


@router.post("/checkout", response_model=list[OrderRead], status_code=status.HTTP_201_CREATED)
async def checkout(data: CheckoutRequest, user: CurrentUser, db: DbSession) -> list[OrderRead]:
    """Reserve the cart's slots and create pending orders. Pay each one with POST /finance/payments."""
    return [OrderRead.model_validate(o) for o in await CommerceService(db).checkout(user, data)]


# ---- Payment methods ------------------------------------------------------------------------
@router.get("/payment-methods", response_model=list[PaymentMethodRead])
async def list_payment_methods(user: CurrentUser, db: DbSession) -> list[PaymentMethodRead]:
    items = await CommerceService(db).payment_methods.list(user_id=user.id, limit=50)
    return [PaymentMethodRead.model_validate(m) for m in items]


@router.post("/payment-methods", response_model=PaymentMethodRead, status_code=status.HTTP_201_CREATED)
async def add_payment_method(data: PaymentMethodCreate, user: CurrentUser, db: DbSession) -> PaymentMethodRead:
    return PaymentMethodRead.model_validate(await CommerceService(db).add_payment_method(user, data))


@router.post("/payment-methods/{method_id}/default", response_model=PaymentMethodRead)
async def set_default_payment_method(method_id: uuid.UUID, user: CurrentUser, db: DbSession) -> PaymentMethodRead:
    return PaymentMethodRead.model_validate(await CommerceService(db).set_default_payment_method(user, method_id))


@router.delete("/payment-methods/{method_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_payment_method(method_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await CommerceService(db).remove_payment_method(user, method_id)


# ---- Orders ----------------------------------------------------------------------------------
@router.post("/orders/from-allocation/{allocation_id}", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def order_from_allocation(allocation_id: uuid.UUID, data: CheckoutRequest, user: CurrentUser, db: DbSession) -> OrderRead:
    return OrderRead.model_validate(await CommerceService(db).order_from_allocation(user, allocation_id, data))


@router.get("/orders/mine", response_model=Page[OrderRead])
async def my_orders(
    user: CurrentUser, db: DbSession, page: PaginationDep, status_filter: OrderStatus | None = None
) -> Page[OrderRead]:
    repo = CommerceService(db).orders
    filters = {"buyer_id": user.id, "status": status_filter}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[OrderRead.model_validate(o) for o in items], total=await repo.count(**filters), **page.model_dump())


@router.get("/orders/business/{business_id}", response_model=Page[OrderRead])
async def business_orders(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: PaginationDep,
    status_filter: OrderStatus | None = None,
) -> Page[OrderRead]:
    await require_business_role(db, business_id, user)
    repo = CommerceService(db).orders
    filters = {"business_id": business_id, "status": status_filter}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[OrderRead.model_validate(o) for o in items], total=await repo.count(**filters), **page.model_dump())


@router.get("/orders/{order_id}", response_model=OrderDetail)
async def get_order(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderDetail:
    service = CommerceService(db)
    return await service.order_detail(await service.get_order(order_id, user))


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderRead:
    return OrderRead.model_validate(await CommerceService(db).cancel_order(order_id, user))


@router.post("/orders/{order_id}/status", response_model=OrderRead)
async def update_order_status(order_id: uuid.UUID, data: OrderStatusUpdate, user: CurrentUser, db: DbSession) -> OrderRead:
    return OrderRead.model_validate(await CommerceService(db).update_fulfilment(order_id, data.status, user))


# ---- Refunds ------------------------------------------------------------------------------------
@router.post("/orders/{order_id}/refunds", response_model=RefundRead, status_code=status.HTTP_201_CREATED)
async def request_refund(order_id: uuid.UUID, data: RefundCreate, user: CurrentUser, db: DbSession) -> RefundRead:
    return RefundRead.model_validate(await CommerceService(db).request_refund(order_id, data, user))


@router.get("/orders/{order_id}/refunds", response_model=list[RefundRead])
async def order_refunds(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[RefundRead]:
    service = CommerceService(db)
    await service.get_order(order_id, user)
    return [RefundRead.model_validate(r) for r in await service.refunds.list(order_id=order_id, limit=200)]


@router.get("/refunds", response_model=Page[RefundRead])
async def refund_queue(
    _: ModeratorUser, db: DbSession, page: PaginationDep, status_filter: RefundStatus = RefundStatus.REQUESTED
) -> Page[RefundRead]:
    repo = CommerceService(db).refunds
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    return Page(
        items=[RefundRead.model_validate(r) for r in items], total=await repo.count(status=status_filter), **page.model_dump()
    )


@router.post("/refunds/{refund_id}/review", response_model=RefundRead)
async def review_refund(refund_id: uuid.UUID, data: RefundReview, user: CurrentUser, db: DbSession) -> RefundRead:
    """The selling business's owner or manager, or platform staff, approves or rejects a refund."""
    return RefundRead.model_validate(await CommerceService(db).review_refund(refund_id, data.approve, data.note, user))


# ---- Disputes ---------------------------------------------------------------------------------------
@router.post("/orders/{order_id}/disputes", response_model=DisputeRead, status_code=status.HTTP_201_CREATED)
async def open_dispute(order_id: uuid.UUID, data: DisputeCreate, user: CurrentUser, db: DbSession) -> DisputeRead:
    return DisputeRead.model_validate(await CommerceService(db).open_dispute(order_id, data, user))


@router.get("/disputes", response_model=Page[DisputeRead])
async def dispute_queue(
    _: ModeratorUser, db: DbSession, page: PaginationDep, status_filter: DisputeStatus | None = None
) -> Page[DisputeRead]:
    repo = CommerceService(db).disputes
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    return Page(
        items=[DisputeRead.model_validate(d) for d in items], total=await repo.count(status=status_filter), **page.model_dump()
    )


@router.get("/disputes/{dispute_id}", response_model=DisputeRead)
async def get_dispute(dispute_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DisputeRead:
    return DisputeRead.model_validate(await CommerceService(db).get_dispute(dispute_id, user))


@router.get("/disputes/{dispute_id}/messages", response_model=list[DisputeMessageRead])
async def dispute_messages(dispute_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[DisputeMessageRead]:
    service = CommerceService(db)
    await service.get_dispute(dispute_id, user)
    return [DisputeMessageRead.model_validate(m) for m in await service.dispute_messages.for_dispute(dispute_id)]


@router.post("/disputes/{dispute_id}/messages", response_model=DisputeMessageRead, status_code=status.HTTP_201_CREATED)
async def respond_to_dispute(
    dispute_id: uuid.UUID, data: DisputeMessageCreate, user: CurrentUser, db: DbSession
) -> DisputeMessageRead:
    return DisputeMessageRead.model_validate(await CommerceService(db).add_dispute_message(dispute_id, data.body, user))


@router.post("/disputes/{dispute_id}/escalate", response_model=DisputeRead)
async def escalate_dispute(dispute_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DisputeRead:
    return DisputeRead.model_validate(await CommerceService(db).escalate_dispute(dispute_id, user))


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeRead)
async def resolve_dispute(dispute_id: uuid.UUID, data: DisputeResolve, moderator: ModeratorUser, db: DbSession) -> DisputeRead:
    return DisputeRead.model_validate(await CommerceService(db).resolve_dispute(dispute_id, data, moderator))
