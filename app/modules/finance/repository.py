import uuid
from decimal import Decimal

from sqlalchemy import case, func, or_, select

from app.common.repository import BaseRepository
from app.modules.finance.models import (
    Commission,
    EntryDirection,
    FeeAppliesTo,
    FeeRule,
    Invoice,
    LedgerAccount,
    LedgerEntry,
    Payment,
    PaymentStatus,
)
from app.modules.offer.models import DealType


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    async def get_by_reference_for_update(self, reference: str) -> Payment | None:
        stmt = select(Payment).where(Payment.provider_reference == reference).with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def settled_for_order(self, order_id: uuid.UUID) -> Payment | None:
        stmt = (
            select(Payment)
            .where(
                Payment.order_id == order_id,
                Payment.status.in_((PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED)),
            )
            .with_for_update()
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()


class LedgerRepository(BaseRepository[LedgerEntry]):
    model = LedgerEntry

    async def balance(self, account: LedgerAccount, business_id: uuid.UUID) -> Decimal:
        """Credit-normal balance: credits minus debits."""
        signed = case((LedgerEntry.direction == EntryDirection.CREDIT, LedgerEntry.amount), else_=-LedgerEntry.amount)
        stmt = select(func.coalesce(func.sum(signed), 0)).where(
            LedgerEntry.account == account, LedgerEntry.business_id == business_id
        )
        return Decimal((await self.session.execute(stmt)).scalar_one())


class InvoiceRepository(BaseRepository[Invoice]):
    model = Invoice


class FeeRuleRepository(BaseRepository[FeeRule]):
    model = FeeRule

    async def best_match(
        self, applies_to: FeeAppliesTo, category_id: uuid.UUID | None, deal_type: DealType | None
    ) -> FeeRule | None:
        """The most specific active rule: matching category and deal type beat general rules."""
        stmt = select(FeeRule).where(
            FeeRule.applies_to == applies_to,
            FeeRule.is_active.is_(True),
            or_(FeeRule.category_id.is_(None), FeeRule.category_id == category_id),
            or_(FeeRule.deal_type.is_(None), FeeRule.deal_type == deal_type),
        )
        specificity = case((FeeRule.category_id.is_not(None), 2), else_=0) + case((FeeRule.deal_type.is_not(None), 1), else_=0)
        stmt = stmt.order_by(specificity.desc(), FeeRule.created_at.desc()).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()


class CommissionRepository(BaseRepository[Commission]):
    model = Commission
