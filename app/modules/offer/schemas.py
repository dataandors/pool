import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.common.schemas import ORMModel
from app.db.types import DEFAULT_CURRENCY
from app.modules.offer.models import DealType, OfferStatus


class OfferCreate(BaseModel):
    business_id: uuid.UUID
    category_id: uuid.UUID | None = None
    title: str = Field(max_length=200)
    description: str | None = None
    deal_type: DealType
    unit: str = Field(default="unit", max_length=50)
    units_per_slot: Decimal = Field(default=Decimal(1), gt=0)
    price_per_slot: Decimal = Field(gt=0)
    currency: str = Field(default=DEFAULT_CURRENCY, min_length=3, max_length=3)
    total_slots: int = Field(ge=1)
    min_slots_per_buyer: int = Field(default=1, ge=1)
    max_slots_per_buyer: int | None = Field(default=None, ge=1)
    location: str | None = Field(default=None, max_length=200)
    delivery_info: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    image_urls: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _check_ranges(self) -> OfferCreate:
        if self.max_slots_per_buyer is not None and self.max_slots_per_buyer < self.min_slots_per_buyer:
            raise ValueError("max_slots_per_buyer must be at least min_slots_per_buyer")
        if self.min_slots_per_buyer > self.total_slots:
            raise ValueError("min_slots_per_buyer cannot exceed total_slots")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class OfferUpdate(BaseModel):
    category_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    unit: str | None = Field(default=None, max_length=50)
    units_per_slot: Decimal | None = Field(default=None, gt=0)
    price_per_slot: Decimal | None = Field(default=None, gt=0)
    total_slots: int | None = Field(default=None, ge=1)
    min_slots_per_buyer: int | None = Field(default=None, ge=1)
    max_slots_per_buyer: int | None = Field(default=None, ge=1)
    location: str | None = Field(default=None, max_length=200)
    delivery_info: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class OfferImageCreate(BaseModel):
    url: str
    position: int = 0


class OfferImageRead(ORMModel):
    id: uuid.UUID
    url: str
    position: int


class OfferRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    category_id: uuid.UUID | None
    title: str
    description: str | None
    deal_type: DealType
    status: OfferStatus
    unit: str
    units_per_slot: Decimal
    price_per_slot: Decimal
    currency: str
    total_slots: int
    slots_taken: int
    slots_available: int
    min_slots_per_buyer: int
    max_slots_per_buyer: int | None
    location: str | None
    delivery_info: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    published_at: datetime | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OfferDetail(OfferRead):
    images: list[OfferImageRead] = []
