import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.common.schemas import ORMModel
from app.modules.finance.models import (
    EntryDirection,
    FeeAppliesTo,
    FeeType,
    InvoiceStatus,
    InvoiceType,
    LedgerAccount,
    PaymentStatus,
)
from app.modules.offer.models import DealType


class PaymentInitiate(BaseModel):
    order_id: uuid.UUID


class PaymentRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    payer_id: uuid.UUID
    amount: Decimal
    refunded_amount: Decimal
    currency: str
    provider: str
    provider_reference: str
    status: PaymentStatus
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime


class PaymentStarted(BaseModel):
    payment: PaymentRead
    checkout_url: str | None = Field(description="Send the buyer here to pay; empty for the manual provider")


class PaymentManualConfirm(BaseModel):
    succeeded: bool = True
    reason: str | None = None


class LedgerEntryRead(ORMModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    account: LedgerAccount
    direction: EntryDirection
    amount: Decimal
    currency: str
    business_id: uuid.UUID | None
    user_id: uuid.UUID | None
    reference_type: str
    reference_id: uuid.UUID
    description: str | None
    created_at: datetime


class BusinessBalance(BaseModel):
    business_id: uuid.UUID
    currency: str
    payable: Decimal = Field(description="Owed to the business: sales after commission, less refunds")


class InvoiceRead(ORMModel):
    id: uuid.UUID
    number: str
    invoice_type: InvoiceType
    business_id: uuid.UUID | None
    user_id: uuid.UUID | None
    reference_id: uuid.UUID | None
    amount: Decimal
    currency: str
    status: InvoiceStatus
    line_items: list[dict[str, Any]] | None
    issued_at: datetime | None
    due_at: datetime | None
    paid_at: datetime | None


class InvoiceStatusUpdate(BaseModel):
    status: InvoiceStatus


class FeeRuleCreate(BaseModel):
    code: str = Field(max_length=50)
    name: str = Field(max_length=120)
    applies_to: FeeAppliesTo
    fee_type: FeeType
    value: Decimal = Field(ge=0, description="0.05 means 5% for percentage rules; an amount for flat rules")
    category_id: uuid.UUID | None = None
    deal_type: DealType | None = None


class FeeRuleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    value: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class FeeRuleRead(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    applies_to: FeeAppliesTo
    fee_type: FeeType
    value: Decimal
    category_id: uuid.UUID | None
    deal_type: DealType | None
    is_active: bool


class CommissionRead(ORMModel):
    id: uuid.UUID
    order_id: uuid.UUID
    business_id: uuid.UUID
    fee_rule_id: uuid.UUID | None
    order_amount: Decimal
    rate: Decimal
    amount: Decimal
    created_at: datetime
