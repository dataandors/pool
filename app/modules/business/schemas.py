import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.common.schemas import ORMModel
from app.modules.business.models import (
    ApplicationStatus,
    BusinessStatus,
    DocumentStatus,
    DocumentType,
    MemberRole,
)


class BusinessDetails(BaseModel):
    name: str = Field(max_length=200)
    registration_number: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=100)
    description: str | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, min_length=2, max_length=2, description="ISO 3166-1 alpha-2")
    logo_url: str | None = None


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    tax_id: str | None = Field(default=None, max_length=100)
    description: str | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    logo_url: str | None = None


class BusinessRead(ORMModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    registration_number: str | None
    tax_id: str | None
    description: str | None
    email: str | None
    phone: str | None
    address: str | None
    city: str | None
    state: str | None
    country: str | None
    logo_url: str | None
    status: BusinessStatus
    verified_at: datetime | None
    created_at: datetime


class BusinessPublicRead(ORMModel):
    """What any visitor can see of a seller's profile."""

    id: uuid.UUID
    name: str
    description: str | None
    city: str | None
    state: str | None
    country: str | None
    logo_url: str | None
    verified_at: datetime | None


# ---- Seller applications -----------------------------------------------------
class SellerApplicationCreate(BaseModel):
    business: BusinessDetails
    message: str | None = None


class SellerApplicationReview(BaseModel):
    status: ApplicationStatus = Field(description="under_review, approved or rejected")
    note: str | None = None


class SellerApplicationRead(ORMModel):
    id: uuid.UUID
    applicant_id: uuid.UUID
    business_id: uuid.UUID
    status: ApplicationStatus
    message: str | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


# ---- Documents ------------------------------------------------------------------
class DocumentRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    doc_type: DocumentType
    file_name: str
    content_type: str | None
    size_bytes: int | None
    status: DocumentStatus
    review_note: str | None
    created_at: datetime


class DocumentReview(BaseModel):
    status: DocumentStatus
    note: str | None = None


class DocumentUrl(BaseModel):
    url: str
    expires_in: int


# ---- Members ----------------------------------------------------------------------
class MemberCreate(BaseModel):
    user_id: uuid.UUID
    role: MemberRole = MemberRole.STAFF


class MemberUpdate(BaseModel):
    role: MemberRole


class MemberRead(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    user_id: uuid.UUID
    role: MemberRole
    invited_by: uuid.UUID | None
    created_at: datetime
