from sqlalchemy import select

from app.common.repository import BaseRepository
from app.modules.account.models import NotificationChannel
from app.modules.configuration.models import (
    BusinessSubscription,
    Category,
    NotificationTemplate,
    PromoPeriod,
    SubscriptionPlan,
)


class SubscriptionPlanRepository(BaseRepository[SubscriptionPlan]):
    model = SubscriptionPlan


class BusinessSubscriptionRepository(BaseRepository[BusinessSubscription]):
    model = BusinessSubscription


class CategoryRepository(BaseRepository[Category]):
    model = Category


class PromoPeriodRepository(BaseRepository[PromoPeriod]):
    model = PromoPeriod


class NotificationTemplateRepository(BaseRepository[NotificationTemplate]):
    model = NotificationTemplate

    async def get_active(self, code: str, channel: NotificationChannel) -> NotificationTemplate | None:
        stmt = select(NotificationTemplate).where(
            NotificationTemplate.code == code,
            NotificationTemplate.channel == channel,
            NotificationTemplate.is_active.is_(True),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()
