import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.db.types import DEFAULT_CURRENCY
from app.modules.account.dependencies import CurrentUser, FinanceUser
from app.modules.business.dependencies import require_business_role
from app.modules.finance.gateway import WebhookEvent, get_gateway
from app.modules.finance.models import InvoiceStatus, LedgerAccount, PaymentStatus
from app.modules.finance.schemas import (
    BusinessBalance,
    CommissionRead,
    FeeRuleCreate,
    FeeRuleRead,
    FeeRuleUpdate,
    InvoiceRead,
    InvoiceStatusUpdate,
    LedgerEntryRead,
    PaymentInitiate,
    PaymentManualConfirm,
    PaymentRead,
    PaymentStarted,
)
from app.modules.finance.services import FinanceService

router = APIRouter()


# ---- Payments --------------------------------------------------------------------------
@router.post("/payments", response_model=PaymentStarted, status_code=status.HTTP_201_CREATED)
async def start_payment(data: PaymentInitiate, user: CurrentUser, db: DbSession) -> PaymentStarted:
    payment, checkout_url = await FinanceService(db).initiate_payment(data.order_id, user)
    return PaymentStarted(payment=PaymentRead.model_validate(payment), checkout_url=checkout_url)


@router.get("/payments/mine", response_model=Page[PaymentRead])
async def my_payments(user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[PaymentRead]:
    repo = FinanceService(db).payments
    items = await repo.list(offset=page.offset, limit=page.limit, payer_id=user.id)
    return Page(
        items=[PaymentRead.model_validate(p) for p in items], total=await repo.count(payer_id=user.id), **page.model_dump()
    )


@router.get("/payments", response_model=Page[PaymentRead])
async def list_payments(
    _: FinanceUser, db: DbSession, page: PaginationDep, status_filter: PaymentStatus | None = None
) -> Page[PaymentRead]:
    repo = FinanceService(db).payments
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    return Page(
        items=[PaymentRead.model_validate(p) for p in items], total=await repo.count(status=status_filter), **page.model_dump()
    )


@router.post("/payments/{payment_id}/confirm", response_model=PaymentRead)
async def confirm_payment(payment_id: uuid.UUID, data: PaymentManualConfirm, _: FinanceUser, db: DbSession) -> PaymentRead:
    """Finance staff mark a payment as received (or failed), e.g. for bank transfers."""
    return PaymentRead.model_validate(await FinanceService(db).confirm_manually(payment_id, data.succeeded, data.reason))


@router.post("/payments/webhook", status_code=status.HTTP_200_OK)
async def payment_webhook(request: Request, db: DbSession, x_signature: Annotated[str | None, Header()] = None) -> dict[str, str]:
    """Payment provider callback. The body must be signed; see gateway.py."""
    body = await request.body()
    if not get_gateway().verify_webhook(body, x_signature):
        raise UnauthorizedError("Invalid webhook signature")
    payment = await FinanceService(db).handle_webhook(WebhookEvent.model_validate_json(body))
    return {"status": payment.status.value}


# ---- Ledger and balances ------------------------------------------------------------------
@router.get("/ledger", response_model=Page[LedgerEntryRead])
async def ledger(
    _: FinanceUser,
    db: DbSession,
    page: PaginationDep,
    account: LedgerAccount | None = None,
    business_id: uuid.UUID | None = None,
) -> Page[LedgerEntryRead]:
    repo = FinanceService(db).ledger
    filters = {"account": account, "business_id": business_id}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[LedgerEntryRead.model_validate(e) for e in items], total=await repo.count(**filters), **page.model_dump())


@router.get("/businesses/{business_id}/balance", response_model=BusinessBalance)
async def business_balance(business_id: uuid.UUID, user: CurrentUser, db: DbSession) -> BusinessBalance:
    business = await require_business_role(db, business_id, user)
    payable = await FinanceService(db).business_payable(business.id)
    return BusinessBalance(business_id=business.id, currency=DEFAULT_CURRENCY, payable=payable)


@router.get("/businesses/{business_id}/ledger", response_model=Page[LedgerEntryRead])
async def business_ledger(business_id: uuid.UUID, user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[LedgerEntryRead]:
    await require_business_role(db, business_id, user)
    repo = FinanceService(db).ledger
    filters = {"business_id": business_id, "account": LedgerAccount.SELLER_PAYABLE}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(items=[LedgerEntryRead.model_validate(e) for e in items], total=await repo.count(**filters), **page.model_dump())


# ---- Invoices ----------------------------------------------------------------------------------
@router.get("/invoices/mine", response_model=Page[InvoiceRead])
async def my_invoices(user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[InvoiceRead]:
    repo = FinanceService(db).invoices
    items = await repo.list(offset=page.offset, limit=page.limit, user_id=user.id)
    return Page(
        items=[InvoiceRead.model_validate(i) for i in items], total=await repo.count(user_id=user.id), **page.model_dump()
    )


@router.get("/businesses/{business_id}/invoices", response_model=Page[InvoiceRead])
async def business_invoices(business_id: uuid.UUID, user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[InvoiceRead]:
    await require_business_role(db, business_id, user)
    repo = FinanceService(db).invoices
    items = await repo.list(offset=page.offset, limit=page.limit, business_id=business_id)
    return Page(
        items=[InvoiceRead.model_validate(i) for i in items], total=await repo.count(business_id=business_id), **page.model_dump()
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceRead)
async def get_invoice(invoice_id: uuid.UUID, user: CurrentUser, db: DbSession) -> InvoiceRead:
    invoice = await FinanceService(db).invoices.get_or_404(invoice_id)
    if invoice.user_id != user.id:
        if invoice.business_id is None:
            raise ForbiddenError()
        await require_business_role(db, invoice.business_id, user)
    return InvoiceRead.model_validate(invoice)


@router.get("/invoices", response_model=Page[InvoiceRead])
async def list_invoices(
    _: FinanceUser, db: DbSession, page: PaginationDep, status_filter: InvoiceStatus | None = None
) -> Page[InvoiceRead]:
    repo = FinanceService(db).invoices
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    return Page(
        items=[InvoiceRead.model_validate(i) for i in items], total=await repo.count(status=status_filter), **page.model_dump()
    )


@router.patch("/invoices/{invoice_id}", response_model=InvoiceRead)
async def update_invoice_status(invoice_id: uuid.UUID, data: InvoiceStatusUpdate, _: FinanceUser, db: DbSession) -> InvoiceRead:
    service = FinanceService(db)
    invoice = await service.invoices.update(await service.invoices.get_or_404(invoice_id), {"status": data.status})
    await db.commit()
    return InvoiceRead.model_validate(invoice)


# ---- Fees and commission -------------------------------------------------------------------------
@router.get("/fee-rules", response_model=list[FeeRuleRead])
async def list_fee_rules(_: FinanceUser, db: DbSession) -> list[FeeRuleRead]:
    repo = FinanceService(db).fee_rules
    return [FeeRuleRead.model_validate(r) for r in await repo.list(limit=500, order_by=repo.model.code)]


@router.post("/fee-rules", response_model=FeeRuleRead, status_code=status.HTTP_201_CREATED)
async def create_fee_rule(data: FeeRuleCreate, _: FinanceUser, db: DbSession) -> FeeRuleRead:
    rule = await FinanceService(db).fee_rules.create(**data.model_dump())
    await db.commit()
    return FeeRuleRead.model_validate(rule)


@router.patch("/fee-rules/{rule_id}", response_model=FeeRuleRead)
async def update_fee_rule(rule_id: uuid.UUID, data: FeeRuleUpdate, _: FinanceUser, db: DbSession) -> FeeRuleRead:
    repo = FinanceService(db).fee_rules
    rule = await repo.update(await repo.get_or_404(rule_id), data.model_dump(exclude_unset=True))
    await db.commit()
    return FeeRuleRead.model_validate(rule)


@router.get("/commissions", response_model=Page[CommissionRead])
async def list_commissions(
    _: FinanceUser, db: DbSession, page: PaginationDep, business_id: uuid.UUID | None = None
) -> Page[CommissionRead]:
    repo = FinanceService(db).commissions
    items = await repo.list(offset=page.offset, limit=page.limit, business_id=business_id)
    return Page(
        items=[CommissionRead.model_validate(c) for c in items],
        total=await repo.count(business_id=business_id),
        **page.model_dump(),
    )
