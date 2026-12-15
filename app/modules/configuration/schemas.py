import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.common.schemas import ORMModel
from app.db.types import DEFAULT_CURRENCY
from app.modules.account.models import NotificationChannel
from app.modules.configuration.models import BillingInterval, SubscriptionStatus


# ---- Subscription plans -----------------------------------------------------
class SubscriptionPlanCreate(BaseModel):
    code: str = Field(max_length=50)
    name: str = Field(max_length=120)
    description: str | None = None
    fee: Decimal = Field(ge=0)
    currency: str = Field(default=DEFAULT_CURRENCY, min_length=3, max_length=3)
    interval: BillingInterval
    max_active_offers: int | None = Field(default=None, ge=1)


class SubscriptionPlanUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = None
    fee: Decimal | None = Field(default=None, ge=0)
    max_active_offers: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class SubscriptionPlanRead(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    fee: Decimal
    currency: str
    interval: BillingInterval
    max_active_offers: int | None
    is_active: bool


class SubscriptionRequest(BaseModel):
    business_id: uuid.UUID
    plan_id: uuid.UUID


class SubscriptionReview(BaseModel):
    approve: bool
    note: str | None = None


class BusinessSubscriptionRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    plan_id: uuid.UUID
    status: SubscriptionStatus
    fee: Decimal
    starts_at: datetime | None
    ends_at: datetime | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


# ---- Categories ---------------------------------------------------------------
class CategoryCreate(BaseModel):
    name: str = Field(max_length=120)
    slug: str = Field(max_length=140, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = None
    parent_id: uuid.UUID | None = None
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = None
    parent_id: uuid.UUID | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class CategoryRead(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    parent_id: uuid.UUID | None
    sort_order: int
    is_active: bool


# ---- Promo periods ---------------------------------------------------------------
class PromoPeriodCreate(BaseModel):
    name: str = Field(max_length=80)
    days: int = Field(ge=1, le=365)
    price: Decimal = Field(ge=0)
    currency: str = Field(default=DEFAULT_CURRENCY, min_length=3, max_length=3)


class PromoPeriodUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class PromoPeriodRead(ORMModel):
    id: uuid.UUID
    name: str
    days: int
    price: Decimal
    currency: str
    is_active: bool


# ---- Notification templates ---------------------------------------------------------
class NotificationTemplateCreate(BaseModel):
    code: str = Field(max_length=100)
    channel: NotificationChannel
    subject: str | None = Field(default=None, max_length=200)
    body: str
    description: str | None = None


class NotificationTemplateUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    body: str | None = None
    description: str | None = None
    is_active: bool | None = None


class NotificationTemplateRead(ORMModel):
    id: uuid.UUID
    code: str
    channel: NotificationChannel
    subject: str | None
    body: str
    description: str | None
    is_active: bool
