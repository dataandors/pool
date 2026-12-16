"""Configuration endpoints. Lists are public; changes need an admin
(or finance staff, for subscription fee approval)."""

import uuid

from fastapi import APIRouter, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import AdAdminUser, AdminUser, CurrentUser, FinanceUser
from app.modules.business.dependencies import MANAGE_ROLES, require_business_role
from app.modules.configuration.models import SubscriptionStatus
from app.modules.configuration.schemas import (
    BusinessSubscriptionRead,
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    NotificationTemplateCreate,
    NotificationTemplateRead,
    NotificationTemplateUpdate,
    PromoPeriodCreate,
    PromoPeriodRead,
    PromoPeriodUpdate,
    SubscriptionPlanCreate,
    SubscriptionPlanRead,
    SubscriptionPlanUpdate,
    SubscriptionRequest,
    SubscriptionReview,
)
from app.modules.configuration.services import ConfigurationService

router = APIRouter()


# ---- Subscription plans and fee approval -----------------------------------------
@router.get("/subscription-plans", response_model=list[SubscriptionPlanRead])
async def list_plans(db: DbSession, include_inactive: bool = False) -> list[SubscriptionPlanRead]:
    plans = await ConfigurationService(db).plans.list(limit=200, is_active=None if include_inactive else True)
    return [SubscriptionPlanRead.model_validate(p) for p in plans]


@router.post("/subscription-plans", response_model=SubscriptionPlanRead, status_code=status.HTTP_201_CREATED)
async def create_plan(data: SubscriptionPlanCreate, _: AdminUser, db: DbSession) -> SubscriptionPlanRead:
    return SubscriptionPlanRead.model_validate(await ConfigurationService(db).create_plan(data))


@router.patch("/subscription-plans/{plan_id}", response_model=SubscriptionPlanRead)
async def update_plan(plan_id: uuid.UUID, data: SubscriptionPlanUpdate, _: AdminUser, db: DbSession) -> SubscriptionPlanRead:
    return SubscriptionPlanRead.model_validate(await ConfigurationService(db).update_plan(plan_id, data))


@router.post("/subscriptions", response_model=BusinessSubscriptionRead, status_code=status.HTTP_201_CREATED)
async def request_subscription(data: SubscriptionRequest, user: CurrentUser, db: DbSession) -> BusinessSubscriptionRead:
    await require_business_role(db, data.business_id, user, MANAGE_ROLES)
    sub = await ConfigurationService(db).request_subscription(data.business_id, data.plan_id)
    return BusinessSubscriptionRead.model_validate(sub)


@router.get("/subscriptions", response_model=Page[BusinessSubscriptionRead])
async def list_subscriptions(
    _: FinanceUser,
    db: DbSession,
    page: PaginationDep,
    status_filter: SubscriptionStatus | None = None,
    business_id: uuid.UUID | None = None,
) -> Page[BusinessSubscriptionRead]:
    repo = ConfigurationService(db).subscriptions
    filters = {"status": status_filter, "business_id": business_id}
    items = await repo.list(offset=page.offset, limit=page.limit, **filters)
    return Page(
        items=[BusinessSubscriptionRead.model_validate(i) for i in items],
        total=await repo.count(**filters),
        **page.model_dump(),
    )


@router.post("/subscriptions/{subscription_id}/review", response_model=BusinessSubscriptionRead)
async def review_subscription(
    subscription_id: uuid.UUID, review: SubscriptionReview, reviewer: FinanceUser, db: DbSession
) -> BusinessSubscriptionRead:
    sub = await ConfigurationService(db).review_subscription(subscription_id, review, reviewer)
    return BusinessSubscriptionRead.model_validate(sub)


# ---- Categories ------------------------------------------------------------------------
@router.get("/categories", response_model=list[CategoryRead])
async def list_categories(db: DbSession, include_inactive: bool = False) -> list[CategoryRead]:
    repo = ConfigurationService(db).categories
    items = await repo.list(limit=500, is_active=None if include_inactive else True, order_by=repo.model.sort_order)
    return [CategoryRead.model_validate(c) for c in items]


@router.post("/categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
async def create_category(data: CategoryCreate, _: AdminUser, db: DbSession) -> CategoryRead:
    return CategoryRead.model_validate(await ConfigurationService(db).create_category(data))


@router.patch("/categories/{category_id}", response_model=CategoryRead)
async def update_category(category_id: uuid.UUID, data: CategoryUpdate, _: AdminUser, db: DbSession) -> CategoryRead:
    return CategoryRead.model_validate(await ConfigurationService(db).update_category(category_id, data))


# ---- Promo period lengths ------------------------------------------------------------------
@router.get("/promo-periods", response_model=list[PromoPeriodRead])
async def list_promo_periods(db: DbSession, include_inactive: bool = False) -> list[PromoPeriodRead]:
    repo = ConfigurationService(db).promo_periods
    items = await repo.list(limit=100, is_active=None if include_inactive else True, order_by=repo.model.days)
    return [PromoPeriodRead.model_validate(p) for p in items]


@router.post("/promo-periods", response_model=PromoPeriodRead, status_code=status.HTTP_201_CREATED)
async def create_promo_period(data: PromoPeriodCreate, _: AdAdminUser, db: DbSession) -> PromoPeriodRead:
    return PromoPeriodRead.model_validate(await ConfigurationService(db).create_promo_period(data))


@router.patch("/promo-periods/{period_id}", response_model=PromoPeriodRead)
async def update_promo_period(period_id: uuid.UUID, data: PromoPeriodUpdate, _: AdAdminUser, db: DbSession) -> PromoPeriodRead:
    return PromoPeriodRead.model_validate(await ConfigurationService(db).update_promo_period(period_id, data))


# ---- Notification templates ---------------------------------------------------------------------
@router.get("/notification-templates", response_model=list[NotificationTemplateRead])
async def list_templates(_: AdminUser, db: DbSession) -> list[NotificationTemplateRead]:
    repo = ConfigurationService(db).templates
    return [NotificationTemplateRead.model_validate(t) for t in await repo.list(limit=500, order_by=repo.model.code)]


@router.post("/notification-templates", response_model=NotificationTemplateRead, status_code=status.HTTP_201_CREATED)
async def create_template(data: NotificationTemplateCreate, _: AdminUser, db: DbSession) -> NotificationTemplateRead:
    return NotificationTemplateRead.model_validate(await ConfigurationService(db).create_template(data))


@router.patch("/notification-templates/{template_id}", response_model=NotificationTemplateRead)
async def update_template(
    template_id: uuid.UUID, data: NotificationTemplateUpdate, _: AdminUser, db: DbSession
) -> NotificationTemplateRead:
    return NotificationTemplateRead.model_validate(await ConfigurationService(db).update_template(template_id, data))
