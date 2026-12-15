import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.common.schemas import ORMModel
from app.modules.promo.models import PromoPlacement, PromoStatus


class PromoCreate(BaseModel):
    business_id: uuid.UUID
    offer_id: uuid.UUID | None = None
    period_id: uuid.UUID = Field(description="A promo period from configuration; sets the length and price")
    placement: PromoPlacement
    title: str = Field(max_length=200)
    body: str | None = None
    image_url: str | None = None
    starts_at: datetime | None = Field(default=None, description="Defaults to now")


class PromoUpdate(BaseModel):
    """Content changes; only allowed while the promo waits for review."""

    title: str | None = Field(default=None, max_length=200)
    body: str | None = None
    image_url: str | None = None
    placement: PromoPlacement | None = None


class PromoExtend(BaseModel):
    period_id: uuid.UUID


class PromoCancel(BaseModel):
    reason: str | None = None


class PromoModerate(BaseModel):
    action: PromoStatus = Field(description="approved, rejected or cancelled")
    note: str | None = None


class PromoRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    offer_id: uuid.UUID | None
    period_id: uuid.UUID | None
    placement: PromoPlacement
    title: str
    body: str | None
    image_url: str | None
    starts_at: datetime
    ends_at: datetime
    amount: Decimal
    currency: str
    status: PromoStatus
    is_live: bool
    moderation_note: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    created_at: datetime


class PromoExtensionRead(ORMModel):
    id: uuid.UUID
    promo_id: uuid.UUID
    days: int
    amount: Decimal
    previous_ends_at: datetime
    new_ends_at: datetime
    created_at: datetime
