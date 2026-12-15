import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.common.schemas import ORMModel
from app.modules.slot.models import AllocationStatus, InviteStatus


class SlotReserve(BaseModel):
    slots: int = Field(ge=1)
    invite_token: str | None = Field(default=None, description="Token from an invite, if the buyer was invited")


class AllocationRead(ORMModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    user_id: uuid.UUID
    slots: int
    price_per_slot: Decimal
    amount: Decimal
    status: AllocationStatus
    reserved_until: datetime | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class InviteCreate(BaseModel):
    invitee_email: EmailStr | None = None
    invitee_user_id: uuid.UUID | None = None
    suggested_slots: int | None = Field(default=None, ge=1)
    message: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _one_target(self) -> InviteCreate:
        if not self.invitee_email and not self.invitee_user_id:
            raise ValueError("Give invitee_email or invitee_user_id")
        return self


class InviteRead(ORMModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    inviter_id: uuid.UUID
    invitee_email: str | None
    invitee_user_id: uuid.UUID | None
    suggested_slots: int | None
    message: str | None
    status: InviteStatus
    expires_at: datetime
    responded_at: datetime | None
    created_at: datetime


class InviteCreated(InviteRead):
    token: str = Field(description="Share this with the invitee; it is shown only once")


class SlotStatistics(BaseModel):
    offer_id: uuid.UUID
    total_slots: int
    slots_reserved: int
    slots_confirmed: int
    slots_available: int
    fill_rate: float = Field(description="Share of slots taken (reserved or confirmed), 0 to 1")
    buyers: int
    confirmed_revenue: Decimal
    pending_revenue: Decimal
    invites_sent: int
    invites_accepted: int
