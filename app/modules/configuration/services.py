import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError
from app.modules.account.models import User
from app.modules.configuration.models import (
    BillingInterval,
    BusinessSubscription,
    Category,
    NotificationTemplate,
    PromoPeriod,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.configuration.repository import (
    BusinessSubscriptionRepository,
    CategoryRepository,
    NotificationTemplateRepository,
    PromoPeriodRepository,
    SubscriptionPlanRepository,
)
from app.modules.configuration.schemas import (
    CategoryCreate,
    CategoryUpdate,
    NotificationTemplateCreate,
    NotificationTemplateUpdate,
    PromoPeriodCreate,
    PromoPeriodUpdate,
    SubscriptionPlanCreate,
    SubscriptionPlanUpdate,
    SubscriptionReview,
)

_INTERVAL_DAYS = {BillingInterval.MONTHLY: 30, BillingInterval.QUARTERLY: 91, BillingInterval.YEARLY: 365}


class ConfigurationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.plans = SubscriptionPlanRepository(session)
        self.subscriptions = BusinessSubscriptionRepository(session)
        self.categories = CategoryRepository(session)
        self.promo_periods = PromoPeriodRepository(session)
        self.templates = NotificationTemplateRepository(session)

    # ---- Subscription plans and fee approval ---------------------------------
    async def create_plan(self, data: SubscriptionPlanCreate) -> SubscriptionPlan:
        plan = await self.plans.create(**data.model_dump())
        await self.session.commit()
        return plan

    async def update_plan(self, plan_id: uuid.UUID, data: SubscriptionPlanUpdate) -> SubscriptionPlan:
        plan = await self.plans.update(await self.plans.get_or_404(plan_id), data.model_dump(exclude_unset=True))
        await self.session.commit()
        return plan

    async def request_subscription(self, business_id: uuid.UUID, plan_id: uuid.UUID) -> BusinessSubscription:
        plan = await self.plans.get_or_404(plan_id)
        if not plan.is_active:
            raise BadRequestError("This plan is not available")
        pending = await self.subscriptions.get_by(business_id=business_id, status=SubscriptionStatus.PENDING)
        if pending is not None:
            raise ConflictError("This business already has a subscription waiting for approval")
        sub = await self.subscriptions.create(business_id=business_id, plan_id=plan.id, fee=plan.fee)
        await self.session.commit()
        return sub

    async def review_subscription(
        self, subscription_id: uuid.UUID, review: SubscriptionReview, reviewer: User
    ) -> BusinessSubscription:
        sub = await self.subscriptions.get_or_404(subscription_id)
        if sub.status != SubscriptionStatus.PENDING:
            raise BadRequestError("Only pending subscriptions can be reviewed")
        now = datetime.now(UTC)
        values: dict[str, object] = {"reviewed_by": reviewer.id, "reviewed_at": now, "review_note": review.note}
        if review.approve:
            plan = await self.plans.get_or_404(sub.plan_id)
            values.update(
                status=SubscriptionStatus.APPROVED, starts_at=now, ends_at=now + timedelta(days=_INTERVAL_DAYS[plan.interval])
            )
        else:
            values["status"] = SubscriptionStatus.REJECTED
        sub = await self.subscriptions.update(sub, values)
        await self.session.commit()
        return sub

    # ---- Categories -------------------------------------------------------------
    async def create_category(self, data: CategoryCreate) -> Category:
        category = await self.categories.create(**data.model_dump())
        await self.session.commit()
        return category

    async def update_category(self, category_id: uuid.UUID, data: CategoryUpdate) -> Category:
        if data.parent_id == category_id:
            raise BadRequestError("A category cannot be its own parent")
        category = await self.categories.update(
            await self.categories.get_or_404(category_id), data.model_dump(exclude_unset=True)
        )
        await self.session.commit()
        return category

    # ---- Promo periods ------------------------------------------------------------
    async def create_promo_period(self, data: PromoPeriodCreate) -> PromoPeriod:
        period = await self.promo_periods.create(**data.model_dump())
        await self.session.commit()
        return period

    async def update_promo_period(self, period_id: uuid.UUID, data: PromoPeriodUpdate) -> PromoPeriod:
        period = await self.promo_periods.update(
            await self.promo_periods.get_or_404(period_id), data.model_dump(exclude_unset=True)
        )
        await self.session.commit()
        return period

    # ---- Notification templates -------------------------------------------------------
    async def create_template(self, data: NotificationTemplateCreate) -> NotificationTemplate:
        template = await self.templates.create(**data.model_dump())
        await self.session.commit()
        return template

    async def update_template(self, template_id: uuid.UUID, data: NotificationTemplateUpdate) -> NotificationTemplate:
        template = await self.templates.update(await self.templates.get_or_404(template_id), data.model_dump(exclude_unset=True))
        await self.session.commit()
        return template
