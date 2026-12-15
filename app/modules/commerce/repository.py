import uuid

from sqlalchemy import select, update

from app.common.repository import BaseRepository
from app.modules.commerce.models import (
    Cart,
    CartItem,
    Dispute,
    DisputeMessage,
    DisputeStatus,
    Order,
    OrderItem,
    PaymentMethod,
    RefundRequest,
)


class CartRepository(BaseRepository[Cart]):
    model = Cart


class CartItemRepository(BaseRepository[CartItem]):
    model = CartItem

    async def for_cart(self, cart_id: uuid.UUID) -> list[CartItem]:
        stmt = select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.created_at)
        return list((await self.session.execute(stmt)).scalars().all())


class PaymentMethodRepository(BaseRepository[PaymentMethod]):
    model = PaymentMethod

    async def clear_default(self, user_id: uuid.UUID) -> None:
        await self.session.execute(update(PaymentMethod).where(PaymentMethod.user_id == user_id).values(is_default=False))


class OrderRepository(BaseRepository[Order]):
    model = Order

    async def get_for_update(self, order_id: uuid.UUID) -> Order | None:
        stmt = select(Order).where(Order.id == order_id).with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()


class OrderItemRepository(BaseRepository[OrderItem]):
    model = OrderItem

    async def for_order(self, order_id: uuid.UUID) -> list[OrderItem]:
        stmt = select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.created_at)
        return list((await self.session.execute(stmt)).scalars().all())


class RefundRepository(BaseRepository[RefundRequest]):
    model = RefundRequest


class DisputeRepository(BaseRepository[Dispute]):
    model = Dispute

    async def open_for_order(self, order_id: uuid.UUID) -> Dispute | None:
        stmt = select(Dispute).where(
            Dispute.order_id == order_id,
            Dispute.status.in_((DisputeStatus.OPEN, DisputeStatus.SELLER_RESPONDED, DisputeStatus.UNDER_REVIEW)),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()


class DisputeMessageRepository(BaseRepository[DisputeMessage]):
    model = DisputeMessage

    async def for_dispute(self, dispute_id: uuid.UUID) -> list[DisputeMessage]:
        stmt = select(DisputeMessage).where(DisputeMessage.dispute_id == dispute_id).order_by(DisputeMessage.created_at)
        return list((await self.session.execute(stmt)).scalars().all())
