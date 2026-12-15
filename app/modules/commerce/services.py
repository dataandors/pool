"""Cart, checkout, orders, refunds and disputes.

Checkout reserves slots through the slot module and creates one order per
business. Payment and money movements (refunds) go through the finance module.
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.common.numbers import reference_number
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.modules.account.models import ADMIN_ROLES, RoleName, User
from app.modules.business.dependencies import MANAGE_ROLES, is_admin, require_business_role
from app.modules.business.repository import BusinessMemberRepository
from app.modules.commerce.models import (
    PAID_STATUSES,
    Cart,
    Dispute,
    DisputeMessage,
    DisputeOutcome,
    DisputeStatus,
    Order,
    OrderStatus,
    PaymentMethod,
    RefundRequest,
    RefundStatus,
)
from app.modules.commerce.repository import (
    CartItemRepository,
    CartRepository,
    DisputeMessageRepository,
    DisputeRepository,
    OrderItemRepository,
    OrderRepository,
    PaymentMethodRepository,
    RefundRepository,
)
from app.modules.commerce.schemas import (
    CartItemRead,
    CartRead,
    CheckoutRequest,
    DisputeCreate,
    DisputeResolve,
    OrderDetail,
    OrderItemRead,
    PaymentMethodCreate,
    RefundCreate,
)
from app.modules.offer.models import Offer
from app.modules.offer.repository import OfferRepository
from app.modules.slot.models import AllocationStatus
from app.modules.slot.repository import AllocationRepository
from app.modules.slot.services import SlotService

_STAFF_ROLES = ADMIN_ROLES | {RoleName.MODERATOR, RoleName.FINANCE}


class CommerceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.carts = CartRepository(session)
        self.cart_items = CartItemRepository(session)
        self.payment_methods = PaymentMethodRepository(session)
        self.orders = OrderRepository(session)
        self.order_items = OrderItemRepository(session)
        self.refunds = RefundRepository(session)
        self.disputes = DisputeRepository(session)
        self.dispute_messages = DisputeMessageRepository(session)
        self.offers = OfferRepository(session)

    # ---- Cart ----------------------------------------------------------------------
    async def _cart(self, user: User) -> Cart:
        cart = await self.carts.get_by(user_id=user.id)
        return cart or await self.carts.create(user_id=user.id)

    async def view_cart(self, user: User) -> CartRead:
        cart = await self._cart(user)
        await self.session.commit()
        items: list[CartItemRead] = []
        total = Decimal(0)
        for item in await self.cart_items.for_cart(cart.id):
            offer = await self.offers.get(item.offer_id)
            line = offer.price_per_slot * item.slots if offer else None
            total += line or 0
            items.append(
                CartItemRead(
                    id=item.id,
                    offer_id=item.offer_id,
                    slots=item.slots,
                    title=offer.title if offer else None,
                    price_per_slot=offer.price_per_slot if offer else None,
                    line_total=line,
                    slots_available=offer.slots_available if offer else None,
                )
            )
        return CartRead(id=cart.id, items=items, total=total)

    async def set_cart_item(self, user: User, offer_id: uuid.UUID, slots: int) -> CartRead:
        await self.offers.get_or_404(offer_id)
        cart = await self._cart(user)
        item = await self.cart_items.get_by(cart_id=cart.id, offer_id=offer_id)
        if item:
            item.slots = slots
            await self.cart_items.flush()
        else:
            await self.cart_items.create(cart_id=cart.id, offer_id=offer_id, slots=slots)
        await self.session.commit()
        return await self.view_cart(user)

    async def remove_cart_item(self, user: User, item_id: uuid.UUID) -> CartRead:
        cart = await self._cart(user)
        item = await self.cart_items.get(item_id)
        if item is None or item.cart_id != cart.id:
            raise NotFoundError("Cart item not found")
        await self.cart_items.delete(item)
        await self.session.commit()
        return await self.view_cart(user)

    async def clear_cart(self, user: User) -> None:
        cart = await self._cart(user)
        await self.cart_items.delete_where(cart_id=cart.id)
        await self.session.commit()

    # ---- Checkout and orders --------------------------------------------------------------
    async def checkout(self, user: User, data: CheckoutRequest) -> list[Order]:
        """Reserve the cart's slots and create one pending order per business."""
        await self._check_payment_method(user, data.payment_method_id)
        cart = await self._cart(user)
        items = await self.cart_items.for_cart(cart.id)
        if not items:
            raise BadRequestError("Your cart is empty")

        allocations = AllocationRepository(self.session)
        by_business: dict[uuid.UUID, list[tuple[Offer, int]]] = defaultdict(list)
        for item in items:
            offer = await self.offers.get_or_404(item.offer_id)
            if await allocations.get_by(offer_id=offer.id, user_id=user.id, status=AllocationStatus.RESERVED):
                raise ConflictError(
                    f"You already have unpaid slots reserved on '{offer.title}'. Pay for or cancel them first.",
                    code="reservation_exists",
                )
            by_business[offer.business_id].append((offer, item.slots))

        slot_service = SlotService(self.session)
        orders: list[Order] = []
        for business_id, lines in by_business.items():
            order = await self.orders.create(
                number=reference_number("ORD"),
                buyer_id=user.id,
                business_id=business_id,
                payment_method_id=data.payment_method_id,
                total_amount=Decimal(0),
                currency=lines[0][0].currency,
                notes=data.notes,
            )
            total = Decimal(0)
            for offer, slots in lines:
                allocation = await slot_service.reserve(offer.id, user, slots, commit=False)
                await self.order_items.create(
                    order_id=order.id,
                    offer_id=offer.id,
                    allocation_id=allocation.id,
                    title=offer.title,
                    slots=slots,
                    price_per_slot=allocation.price_per_slot,
                    amount=allocation.price_per_slot * slots,
                )
                total += allocation.price_per_slot * slots
            order.total_amount = total
            orders.append(order)

        await self.cart_items.delete_where(cart_id=cart.id)
        await self.session.commit()
        return orders

    async def order_from_allocation(self, user: User, allocation_id: uuid.UUID, data: CheckoutRequest) -> Order:
        """Create a pending order for slots reserved directly through the slot module."""
        await self._check_payment_method(user, data.payment_method_id)
        allocation = await AllocationRepository(self.session).get(allocation_id)
        if allocation is None or allocation.user_id != user.id:
            raise NotFoundError("Allocation not found")
        if allocation.status != AllocationStatus.RESERVED:
            raise BadRequestError(f"Allocation is {allocation.status.value}")
        if await self.order_items.get_by(allocation_id=allocation.id):
            raise ConflictError("These slots already belong to an order")
        offer = await self.offers.get_or_404(allocation.offer_id)
        order = await self.orders.create(
            number=reference_number("ORD"),
            buyer_id=user.id,
            business_id=offer.business_id,
            payment_method_id=data.payment_method_id,
            total_amount=allocation.amount,
            currency=offer.currency,
            notes=data.notes,
        )
        await self.order_items.create(
            order_id=order.id,
            offer_id=offer.id,
            allocation_id=allocation.id,
            title=offer.title,
            slots=allocation.slots,
            price_per_slot=allocation.price_per_slot,
            amount=allocation.amount,
        )
        await self.session.commit()
        return order

    async def order_detail(self, order: Order) -> OrderDetail:
        items = await self.order_items.for_order(order.id)
        return OrderDetail.model_validate(order).model_copy(update={"items": [OrderItemRead.model_validate(i) for i in items]})

    async def get_order(self, order_id: uuid.UUID, user: User) -> Order:
        order = await self.orders.get_or_404(order_id)
        await self._check_order_access(order, user)
        return order

    async def cancel_order(self, order_id: uuid.UUID, user: User) -> Order:
        order = await self.orders.get_for_update(order_id)
        if order is None or (order.buyer_id != user.id and not is_admin(user)):
            raise NotFoundError("Order not found")
        if order.status != OrderStatus.PENDING_PAYMENT:
            raise BadRequestError("Only unpaid orders can be cancelled; request a refund instead")
        slot_service = SlotService(self.session)
        for item in await self.order_items.for_order(order.id):
            if item.allocation_id:
                await slot_service.release_reserved(item.allocation_id)
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = datetime.now(UTC)
        await self.session.commit()
        return order

    async def update_fulfilment(self, order_id: uuid.UUID, target: OrderStatus, user: User) -> Order:
        """Seller marks an order fulfilled; buyer (or seller, or admin) marks it completed."""
        order = await self.orders.get_or_404(order_id)
        if target == OrderStatus.FULFILLED:
            await require_business_role(self.session, order.business_id, user)
            allowed_from = {OrderStatus.PAID}
        elif target == OrderStatus.COMPLETED:
            if order.buyer_id != user.id:
                await require_business_role(self.session, order.business_id, user)
            allowed_from = {OrderStatus.FULFILLED}
        else:
            raise BadRequestError("Status can only be set to fulfilled or completed here")
        if order.status not in allowed_from:
            raise BadRequestError(f"Cannot move a {order.status.value} order to {target.value}")
        order.status = target
        if target == OrderStatus.FULFILLED:
            order.fulfilled_at = datetime.now(UTC)
        await self.session.commit()
        return order

    # ---- Payment methods -------------------------------------------------------------------
    async def add_payment_method(self, user: User, data: PaymentMethodCreate) -> PaymentMethod:
        existing = await self.payment_methods.count(user_id=user.id)
        if data.is_default or existing == 0:
            await self.payment_methods.clear_default(user.id)
        values = data.model_dump()
        values["is_default"] = data.is_default or existing == 0
        method = await self.payment_methods.create(user_id=user.id, **values)
        await self.session.commit()
        return method

    async def set_default_payment_method(self, user: User, method_id: uuid.UUID) -> PaymentMethod:
        method = await self._own_payment_method(user, method_id)
        await self.payment_methods.clear_default(user.id)
        method.is_default = True
        await self.session.commit()
        await self.session.refresh(method)
        return method

    async def remove_payment_method(self, user: User, method_id: uuid.UUID) -> None:
        await self.payment_methods.delete(await self._own_payment_method(user, method_id))
        await self.session.commit()

    async def _own_payment_method(self, user: User, method_id: uuid.UUID) -> PaymentMethod:
        method = await self.payment_methods.get(method_id)
        if method is None or method.user_id != user.id:
            raise NotFoundError("Payment method not found")
        return method

    async def _check_payment_method(self, user: User, method_id: uuid.UUID | None) -> None:
        if method_id is not None:
            await self._own_payment_method(user, method_id)

    # ---- Refunds ---------------------------------------------------------------------------------
    async def request_refund(self, order_id: uuid.UUID, data: RefundCreate, user: User) -> RefundRequest:
        order = await self.orders.get_or_404(order_id)
        if order.buyer_id != user.id:
            raise NotFoundError("Order not found")
        if order.status not in PAID_STATUSES:
            raise BadRequestError("Only paid orders can be refunded")
        pending = sum(
            (
                r.amount
                for r in await self.refunds.list(order_id=order.id, limit=200)
                if r.status in (RefundStatus.REQUESTED, RefundStatus.APPROVED)
            ),
            Decimal(0),
        )
        refundable = order.total_amount - order.refunded_amount - pending
        amount = data.amount or refundable
        if amount <= 0 or amount > refundable:
            raise BadRequestError(f"At most {refundable} can still be refunded on this order")
        refund = await self.refunds.create(order_id=order.id, requester_id=user.id, amount=amount, reason=data.reason)
        await self.session.commit()
        return refund

    async def review_refund(self, refund_id: uuid.UUID, approve: bool, note: str | None, user: User) -> RefundRequest:
        from app.modules.finance.services import FinanceService

        refund = await self.refunds.get_or_404(refund_id)
        order = await self.orders.get_or_404(refund.order_id)
        if not user.role_names & _STAFF_ROLES:
            await require_business_role(self.session, order.business_id, user, MANAGE_ROLES)
        if refund.status != RefundStatus.REQUESTED:
            raise BadRequestError(f"Refund is already {refund.status.value}")
        now = datetime.now(UTC)
        refund.reviewed_by = user.id
        refund.reviewed_at = now
        refund.review_note = note
        if approve:
            refund.status = RefundStatus.APPROVED
            await FinanceService(self.session).process_refund(order.id, refund.amount, refund.id, actor=user)
            refund.status = RefundStatus.PROCESSED
            refund.processed_at = datetime.now(UTC)
        else:
            refund.status = RefundStatus.REJECTED
        await self.session.commit()
        await self.session.refresh(refund)
        return refund

    # ---- Disputes ------------------------------------------------------------------------------------
    async def open_dispute(self, order_id: uuid.UUID, data: DisputeCreate, user: User) -> Dispute:
        order = await self.orders.get_for_update(order_id)
        if order is None or order.buyer_id != user.id:
            raise NotFoundError("Order not found")
        if order.status not in PAID_STATUSES or order.status == OrderStatus.DISPUTED:
            raise BadRequestError("A dispute can be opened only on a paid order without an open dispute")
        dispute = await self.disputes.create(
            order_id=order.id,
            opened_by=user.id,
            reason=data.reason,
            description=data.description,
            order_status_before=order.status,
        )
        order.status = OrderStatus.DISPUTED
        await self.session.commit()
        return dispute

    async def get_dispute(self, dispute_id: uuid.UUID, user: User) -> Dispute:
        dispute = await self.disputes.get_or_404(dispute_id)
        await self._check_order_access(await self.orders.get_or_404(dispute.order_id), user)
        return dispute

    async def add_dispute_message(self, dispute_id: uuid.UUID, body: str, user: User) -> DisputeMessage:
        dispute = await self.get_dispute(dispute_id, user)
        if dispute.status in (DisputeStatus.RESOLVED, DisputeStatus.CLOSED):
            raise BadRequestError("This dispute is closed")
        order = await self.orders.get_or_404(dispute.order_id)
        is_seller = await BusinessMemberRepository(self.session).get_by(business_id=order.business_id, user_id=user.id)
        if is_seller and dispute.status == DisputeStatus.OPEN:
            dispute.status = DisputeStatus.SELLER_RESPONDED
        message = await self.dispute_messages.create(dispute_id=dispute.id, author_id=user.id, body=body)
        await self.session.commit()
        return message

    async def escalate_dispute(self, dispute_id: uuid.UUID, user: User) -> Dispute:
        """Either party asks platform staff to step in."""
        dispute = await self.get_dispute(dispute_id, user)
        if dispute.status not in (DisputeStatus.OPEN, DisputeStatus.SELLER_RESPONDED):
            raise BadRequestError(f"Dispute is {dispute.status.value}")
        dispute.status = DisputeStatus.UNDER_REVIEW
        await self.session.commit()
        return dispute

    async def resolve_dispute(self, dispute_id: uuid.UUID, data: DisputeResolve, moderator: User) -> Dispute:
        from app.modules.finance.services import FinanceService

        dispute = await self.disputes.get_or_404(dispute_id)
        if dispute.status in (DisputeStatus.RESOLVED, DisputeStatus.CLOSED):
            raise BadRequestError("This dispute is already closed")
        order = await self.orders.get_for_update(dispute.order_id)
        if order is None:
            raise NotFoundError("Order not found")
        if data.outcome in (DisputeOutcome.BUYER_FAVOUR, DisputeOutcome.SPLIT) and not data.refund_amount:
            raise BadRequestError("Give refund_amount when the outcome favours the buyer")

        # Give the order back its pre-dispute status; a refund below then moves it on.
        order.status = dispute.order_status_before
        if data.refund_amount:
            await FinanceService(self.session).process_refund(order.id, data.refund_amount, dispute.id, actor=moderator)

        now = datetime.now(UTC)
        dispute.status = DisputeStatus.RESOLVED
        dispute.outcome = data.outcome
        dispute.resolution = data.resolution
        dispute.refund_amount = data.refund_amount
        dispute.resolved_by = moderator.id
        dispute.resolved_at = now
        await self.session.commit()
        await self.session.refresh(dispute)
        return dispute

    # ---- Access ----------------------------------------------------------------------------------------
    async def _check_order_access(self, order: Order, user: User) -> None:
        if order.buyer_id == user.id or user.role_names & _STAFF_ROLES:
            return
        if await BusinessMemberRepository(self.session).get_by(business_id=order.business_id, user_id=user.id):
            return
        raise ForbiddenError("You cannot view this order")
