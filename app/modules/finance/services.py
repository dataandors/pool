"""Payments, commission, ledger postings, invoices and refunds."""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.common.numbers import reference_number
from app.core.config import settings
from app.core.exceptions import AppError, BadRequestError, NotFoundError
from app.modules.account.models import User
from app.modules.commerce.models import Order, OrderStatus
from app.modules.commerce.repository import OrderItemRepository, OrderRepository
from app.modules.finance.gateway import WebhookEvent, get_gateway
from app.modules.finance.models import (
    Commission,
    EntryDirection,
    FeeAppliesTo,
    FeeType,
    InvoiceStatus,
    InvoiceType,
    LedgerAccount,
    Payment,
    PaymentStatus,
)
from app.modules.finance.repository import (
    CommissionRepository,
    FeeRuleRepository,
    InvoiceRepository,
    LedgerRepository,
    PaymentRepository,
)
from app.modules.offer.repository import OfferRepository
from app.modules.slot.services import SlotService

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class FinanceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.payments = PaymentRepository(session)
        self.ledger = LedgerRepository(session)
        self.invoices = InvoiceRepository(session)
        self.fee_rules = FeeRuleRepository(session)
        self.commissions = CommissionRepository(session)
        self.orders = OrderRepository(session)
        self.order_items = OrderItemRepository(session)

    # ---- Payments ----------------------------------------------------------------------
    async def initiate_payment(self, order_id: uuid.UUID, user: User) -> tuple[Payment, str | None]:
        order = await self.orders.get_or_404(order_id)
        if order.buyer_id != user.id:
            raise NotFoundError("Order not found")
        if order.status != OrderStatus.PENDING_PAYMENT:
            raise BadRequestError(f"Order is {order.status.value}")
        existing = await self.payments.get_by(order_id=order.id, status=PaymentStatus.PENDING)
        if existing is not None:
            return existing, None

        gateway = get_gateway()
        session = await gateway.create_checkout(
            amount=order.total_amount, currency=order.currency, email=user.email, order_number=order.number
        )
        payment = await self.payments.create(
            order_id=order.id,
            payer_id=user.id,
            amount=order.total_amount,
            currency=order.currency,
            provider=gateway.name,
            provider_reference=session.reference,
        )
        await self.session.commit()
        return payment, session.checkout_url

    async def handle_webhook(self, event: WebhookEvent) -> Payment:
        payment = await self.payments.get_by_reference_for_update(event.reference)
        if payment is None:
            raise NotFoundError("Payment not found")
        return await self._apply_result(payment, event.status == "succeeded", event.reason, dict(event))

    async def confirm_manually(self, payment_id: uuid.UUID, succeeded: bool, reason: str | None) -> Payment:
        reference = (await self.payments.get_or_404(payment_id)).provider_reference
        payment = await self.payments.get_by_reference_for_update(reference)
        if payment is None:
            raise NotFoundError("Payment not found")
        return await self._apply_result(payment, succeeded, reason, {"manual": True, "reason": reason})

    async def _apply_result(self, payment: Payment, succeeded: bool, reason: str | None, payload: dict) -> Payment:
        if payment.status != PaymentStatus.PENDING:
            return payment  # already handled: webhooks can arrive more than once
        payment.provider_payload = payload
        if not succeeded:
            payment.status = PaymentStatus.FAILED
            payment.failure_reason = reason
            await self.session.commit()
            return payment

        order = await self.orders.get_for_update(payment.order_id)
        if order is None:
            raise NotFoundError("Order not found")
        now = datetime.now(UTC)
        payment.status = PaymentStatus.SUCCEEDED
        payment.paid_at = now
        await self.payments.flush()

        items = await self.order_items.for_order(order.id)
        try:
            await SlotService(self.session).confirm([i.allocation_id for i in items if i.allocation_id])
        except AppError:
            # A reservation ran out before the money arrived and its slots are
            # gone. Book the payment, then refund it in full; that also gives
            # back any of this order's slots that were confirmed.
            order.status = OrderStatus.PAID
            order.paid_at = now
            await self._post_sale(order, payment)
            await self.process_refund(order.id, order.total_amount, payment.id, actor=None)
            await self.session.commit()
            return payment

        order.status = OrderStatus.PAID
        order.paid_at = now
        await self._post_sale(order, payment)
        await self.session.commit()
        return payment

    async def _post_sale(self, order: Order, payment: Payment) -> None:
        """Commission, ledger lines and a paid invoice for a settled order."""
        commission = await self._commission_for(order)
        seller_share = order.total_amount - commission.amount
        tx = uuid.uuid4()
        await self._post(tx, LedgerAccount.CASH, EntryDirection.DEBIT, order.total_amount, order, "payment", payment.id)
        await self._post(tx, LedgerAccount.SELLER_PAYABLE, EntryDirection.CREDIT, seller_share, order, "payment", payment.id)
        await self._post(
            tx, LedgerAccount.COMMISSION_REVENUE, EntryDirection.CREDIT, commission.amount, order, "commission", commission.id
        )

        items = await self.order_items.for_order(order.id)
        await self.invoices.create(
            number=reference_number("INV"),
            invoice_type=InvoiceType.ORDER,
            business_id=order.business_id,
            user_id=order.buyer_id,
            reference_id=order.id,
            amount=order.total_amount,
            currency=order.currency,
            status=InvoiceStatus.PAID,
            line_items=[
                {"title": i.title, "slots": i.slots, "price_per_slot": str(i.price_per_slot), "amount": str(i.amount)}
                for i in items
            ],
            issued_at=payment.paid_at,
            paid_at=payment.paid_at,
        )

    async def _commission_for(self, order: Order) -> Commission:
        existing = await self.commissions.get_by(order_id=order.id)
        if existing:
            return existing
        items = await self.order_items.for_order(order.id)
        offer = await OfferRepository(self.session).get(items[0].offer_id) if items and items[0].offer_id else None
        rule = await self.fee_rules.best_match(
            FeeAppliesTo.ORDER_COMMISSION, offer.category_id if offer else None, offer.deal_type if offer else None
        )
        if rule is None:
            rate = Decimal(str(settings.PLATFORM_COMMISSION_RATE))
            amount = money(order.total_amount * rate)
        elif rule.fee_type == FeeType.PERCENTAGE:
            rate = rule.value
            amount = money(order.total_amount * rate)
        else:
            amount = min(money(rule.value), order.total_amount)
            rate = (amount / order.total_amount).quantize(Decimal("0.0001")) if order.total_amount else Decimal(0)
        return await self.commissions.create(
            order_id=order.id,
            business_id=order.business_id,
            fee_rule_id=rule.id if rule else None,
            order_amount=order.total_amount,
            rate=rate,
            amount=amount,
        )

    # ---- Refunds --------------------------------------------------------------------------
    async def process_refund(
        self,
        order_id: uuid.UUID,
        amount: Decimal,
        reference_id: uuid.UUID,
        *,
        actor: User | None,
    ) -> None:
        """Return `amount` to the buyer and reverse the ledger pro rata. Does not commit."""
        order = await self.orders.get_for_update(order_id)
        if order is None:
            raise NotFoundError("Order not found")
        amount = money(amount)
        refundable = order.total_amount - order.refunded_amount
        if amount <= 0 or amount > refundable:
            raise BadRequestError(f"At most {refundable} can still be refunded on this order")
        payment = await self.payments.settled_for_order(order.id)
        if payment is None:
            raise BadRequestError("This order has no settled payment to refund")

        await get_gateway().refund(reference=payment.provider_reference, amount=amount)

        commission = await self.commissions.get_by(order_id=order.id)
        commission_share = (
            money(commission.amount * amount / order.total_amount) if commission and order.total_amount else Decimal(0)
        )
        tx = uuid.uuid4()
        await self._post(
            tx, LedgerAccount.SELLER_PAYABLE, EntryDirection.DEBIT, amount - commission_share, order, "refund", reference_id
        )
        await self._post(
            tx, LedgerAccount.COMMISSION_REVENUE, EntryDirection.DEBIT, commission_share, order, "refund", reference_id
        )
        await self._post(tx, LedgerAccount.CASH, EntryDirection.CREDIT, amount, order, "refund", reference_id)

        payment.refunded_amount += amount
        order.refunded_amount += amount
        fully_refunded = order.refunded_amount >= order.total_amount
        payment.status = PaymentStatus.REFUNDED if fully_refunded else PaymentStatus.PARTIALLY_REFUNDED
        order.status = OrderStatus.REFUNDED if fully_refunded else OrderStatus.PARTIALLY_REFUNDED

        if fully_refunded:
            slot_service = SlotService(self.session)
            for item in await self.order_items.for_order(order.id):
                if item.allocation_id:
                    await slot_service.release_paid(item.allocation_id)
        await self.payments.flush()

    # ---- Ledger -------------------------------------------------------------------------------
    async def _post(
        self,
        transaction_id: uuid.UUID,
        account: LedgerAccount,
        direction: EntryDirection,
        amount: Decimal,
        order: Order,
        reference_type: str,
        reference_id: uuid.UUID,
    ) -> None:
        if amount <= 0:
            return
        await self.ledger.create(
            transaction_id=transaction_id,
            account=account,
            direction=direction,
            amount=money(amount),
            currency=order.currency,
            business_id=order.business_id,
            user_id=order.buyer_id,
            reference_type=reference_type,
            reference_id=reference_id,
            description=f"Order {order.number}",
        )

    async def business_payable(self, business_id: uuid.UUID) -> Decimal:
        return await self.ledger.balance(LedgerAccount.SELLER_PAYABLE, business_id)
