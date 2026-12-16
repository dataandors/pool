import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.common.schemas import ORMModel
from app.modules.account.models import (
    AccountBusinessStatus,
    BusinessType,
    NotificationChannel,
    PermissionKind,
    PermissionScope,
    RoleName,
    RoleScope,
    User,
    UserRole,
    UserStatus,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PhoneNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9][0-9 \-]{5,30}$")]
CountryCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{1,4}$")]
PermissionKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$", max_length=150)]


# ---- Auth ---------------------------------------------------------------
class SignUpRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: Name | None = None
    last_name: Name | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: uuid.UUID


class SignUpResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    # Empty when Supabase is set to require email confirmation first.
    session: TokenResponse | None = None


# ---- Profile ------------------------------------------------------------
class UserRead(ORMModel):
    id: uuid.UUID
    email: str | None
    first_name: str | None
    last_name: str | None
    status: UserStatus
    registered_at: datetime
    deleted_at: datetime | None
    roles: list[RoleName] = []

    @classmethod
    def from_user(cls, user: User) -> UserRead:
        """Build from an ORM user; `roles` becomes the plain names of the roles held now."""
        data = {name: getattr(user, name) for name in cls.model_fields if name != "roles"}
        return cls(**data, roles=sorted(user.role_names))


class UserUpdate(BaseModel):
    first_name: Name | None = None
    last_name: Name | None = None


# ---- Buyer contacts -------------------------------------------------------
class BuyerContactCreate(BaseModel):
    phone_number: PhoneNumber
    country_code: CountryCode = Field(examples=["+234"])
    state: Name
    lga: Name | None = Field(default=None, description="Local government area")
    postcode: str | None = Field(default=None, max_length=20)
    address_line_1: str = Field(min_length=1, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    is_default: bool = False


class BuyerContactUpdate(BaseModel):
    phone_number: PhoneNumber | None = None
    country_code: CountryCode | None = None
    state: Name | None = None
    lga: Name | None = None
    postcode: str | None = Field(default=None, max_length=20)
    address_line_1: str | None = Field(default=None, min_length=1, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    is_default: bool | None = None


class BuyerContactRead(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    phone_number: str
    country_code: str
    state: str
    lga: str | None
    postcode: str | None
    address_line_1: str
    address_line_2: str | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


# ---- Roles and permissions ------------------------------------------------
class RoleRead(ORMModel):
    role_key: uuid.UUID
    name: RoleName
    scope_type: RoleScope
    requires_mfa: bool


class RoleUpdate(BaseModel):
    requires_mfa: bool | None = None


class UserRoleRead(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role_key: uuid.UUID
    role: RoleName
    granted_by: uuid.UUID | None
    granted_at: datetime
    updated_at: datetime | None
    expires_at: datetime | None

    @classmethod
    def from_grant(cls, grant: UserRole) -> UserRoleRead:
        data = {name: getattr(grant, name) for name in cls.model_fields if name != "role"}
        return cls(**data, role=grant.role.name)


class PermissionCreate(BaseModel):
    key: PermissionKey = Field(examples=["offer.create"])
    parent_key: PermissionKey | None = Field(default=None, examples=["offer"])
    kind: PermissionKind
    description: str | None = None
    is_sensitive: bool = False


class PermissionUpdate(BaseModel):
    parent_key: PermissionKey | None = None
    kind: PermissionKind | None = None
    description: str | None = None
    is_sensitive: bool | None = None


class PermissionRead(ORMModel):
    key: str
    parent_key: str | None
    kind: PermissionKind
    description: str | None
    is_sensitive: bool


class RolePermissionCreate(BaseModel):
    role_key: uuid.UUID
    permission_key: PermissionKey
    scope: PermissionScope
    limits: dict[str, Any] | None = Field(default=None, examples=[{"max_amount": "50000.00"}])


class RolePermissionUpdate(BaseModel):
    scope: PermissionScope | None = None
    limits: dict[str, Any] | None = None


class RolePermissionRead(ORMModel):
    role_key: uuid.UUID
    permission_key: str
    scope: PermissionScope
    limits: dict[str, Any] | None


# ---- Businesses -------------------------------------------------------------
class AccountBusinessCreate(BaseModel):
    business_type: BusinessType


class AccountBusinessUpdate(BaseModel):
    business_type: BusinessType | None = None
    status: AccountBusinessStatus | None = None


class AccountBusinessRead(ORMModel):
    id: uuid.UUID
    business_type: BusinessType
    status: AccountBusinessStatus
    created_at: datetime
    updated_at: datetime


# ---- Sessions and notifications ------------------------------------------
class SessionRead(ORMModel):
    id: uuid.UUID
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    revoked_at: datetime | None


class LoginEventRead(ORMModel):
    id: uuid.UUID
    success: bool
    ip_address: str | None
    user_agent: str | None
    created_at: datetime


class NotificationRead(ORMModel):
    id: uuid.UUID
    template_code: str | None
    channel: NotificationChannel
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime
