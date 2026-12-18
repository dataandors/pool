"""Account and security tables.

- users: the profile row; its id is the same UUID as auth.users.id. Supabase
  Auth keeps the credentials, this table keeps everything else.
- buyer_contacts: a buyer's phone numbers and addresses (several per user).
- roles, user_roles: which roles exist and who holds them.
- permissions, role_permissions: what each role may do, and within what limits.
- businesses: a slim record of a business (goods or services) and its status.
- business_profiles: the details of a seller's business, entered after the seller
  role is approved, and whether those details were approved.
- sessions, login_events, notifications: session tracking and login alerts.
"""

import enum
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import auth_schema  # noqa: F401  (registers auth.users for the foreign key)
from app.db.base import SCHEMA_ACCOUNT, Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_column


# ---- Enums ----------------------------------------------------------------------------
class UserStatus(enum.StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    LOCKED = "locked"
    DEACTIVATED = "deactivated"


class RoleName(enum.StrEnum):
    BUYER = "buyer"
    SELLER_STAFF = "seller_staff"
    SELLER_MANAGER = "seller_manager"
    SELLER_OWNER = "seller_owner"
    FINANCE = "finance"
    AD_ADMIN = "ad_admin"  # runs promo ads: reviews promos, sets promo periods
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


class RoleScope(enum.StrEnum):
    """What a role applies to: the buyer's own account, a business, or the whole platform."""

    BUYER = "buyer"
    BUSINESS = "business"
    PLATFORM = "platform"


class PermissionKind(enum.StrEnum):
    """A group collects related permissions (via parent_key); an action is what gets granted."""

    GROUP = "group"
    ACTION = "action"


class PermissionScope(enum.StrEnum):
    """How far a granted permission reaches."""

    OWN = "own"  # records the user owns
    BUSINESS = "business"  # records of the user's business
    PLATFORM = "platform"  # every record


class BusinessType(enum.StrEnum):
    GOODS = "goods"
    SERVICES = "services"


class AccountBusinessStatus(enum.StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSED = "closed"


class BusinessClass(enum.StrEnum):
    """The legal form of a business."""

    SOLE_OWNER = "sole_owner"
    LIMITED = "limited"
    ENTERPRISE = "enterprise"
    GROUP = "group"


class ProfileStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class NotificationChannel(enum.StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    SMS = "sms"
    PUSH = "push"


SELLER_ROLES = frozenset({RoleName.SELLER_STAFF, RoleName.SELLER_MANAGER, RoleName.SELLER_OWNER})
ADMIN_ROLES = frozenset({RoleName.ADMIN, RoleName.SUPER_ADMIN})

# The roles every database must hold: (scope, requires_mfa). Seed them with
# `python -m app.cli seed-roles`; sign-up needs at least the buyer role.
SYSTEM_ROLES: dict[RoleName, tuple[RoleScope, bool]] = {
    RoleName.BUYER: (RoleScope.BUYER, False),
    RoleName.SELLER_STAFF: (RoleScope.BUSINESS, False),
    RoleName.SELLER_MANAGER: (RoleScope.BUSINESS, False),
    RoleName.SELLER_OWNER: (RoleScope.BUSINESS, False),
    RoleName.FINANCE: (RoleScope.PLATFORM, False),
    RoleName.AD_ADMIN: (RoleScope.PLATFORM, False),
    RoleName.ADMIN: (RoleScope.PLATFORM, False),
    RoleName.SUPER_ADMIN: (RoleScope.PLATFORM, False),
}


# ---- Users ------------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[UserStatus] = mapped_column(
        enum_column(UserStatus), default=UserStatus.ACTIVE, server_default=UserStatus.ACTIVE.value, nullable=False
    )
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Set when the account is deleted (soft delete); null while it is live.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    roles: Mapped[list[UserRole]] = relationship(
        back_populates="user", lazy="selectin", cascade="all, delete-orphan", foreign_keys="UserRole.user_id"
    )
    contacts: Mapped[list[BuyerContact]] = relationship(back_populates="user", lazy="raise", cascade="all, delete-orphan")

    @property
    def role_names(self) -> set[RoleName]:
        """Roles the user holds now; expired grants do not count."""
        now = datetime.now(UTC)
        return {r.role.name for r in self.roles if r.role is not None and (r.expires_at is None or r.expires_at > now)}

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class BuyerContact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A phone number and address for a buyer. created_at/updated_at are the
    record and last-update times."""

    __tablename__ = "buyer_contacts"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    country_code: Mapped[str] = mapped_column(String(8), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    lga: Mapped[str | None] = mapped_column(String(100))  # local government area
    postcode: Mapped[str | None] = mapped_column(String(20))
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    user: Mapped[User] = relationship(back_populates="contacts")


# ---- Roles and permissions ----------------------------------------------------------
class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    role_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid()
    )
    name: Mapped[RoleName] = mapped_column(enum_column(RoleName), unique=True, nullable=False)
    scope_type: Mapped[RoleScope] = mapped_column(enum_column(RoleScope), nullable=False)
    requires_mfa: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)


class UserRole(UUIDPrimaryKeyMixin, Base):
    """A role granted to a user. Every user gets buyer at sign-up; higher roles
    are added as new rows by an admin (granted_by) or by the system (null)."""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_key"), {"schema": SCHEMA_ACCOUNT})

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role_key: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.roles.role_key", ondelete="RESTRICT"), index=True, nullable=False
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="roles", foreign_keys=[user_id])
    role: Mapped[Role] = relationship(lazy="selectin")


class Permission(Base):
    """A permission key such as "offer.create"; parent_key groups keys into a tree."""

    __tablename__ = "permissions"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    key: Mapped[str] = mapped_column(String(150), primary_key=True)
    parent_key: Mapped[str | None] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.permissions.key", ondelete="SET NULL", onupdate="CASCADE"), index=True
    )
    kind: Mapped[PermissionKind] = mapped_column(enum_column(PermissionKind), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)


class RolePermission(Base):
    """Grants a permission to a role, within a scope and optional limits
    (e.g. {"max_amount": "50000.00"})."""

    __tablename__ = "role_permissions"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    role_key: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.roles.role_key", ondelete="CASCADE"), primary_key=True
    )
    permission_key: Mapped[str] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.permissions.key", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True
    )
    scope: Mapped[PermissionScope] = mapped_column(enum_column(PermissionScope), nullable=False)
    limits: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


# ---- Businesses ------------------------------------------------------------------------
class AccountBusiness(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """account.businesses: kept apart from business.businesses on purpose."""

    __tablename__ = "businesses"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    business_type: Mapped[BusinessType] = mapped_column(enum_column(BusinessType), nullable=False)
    status: Mapped[AccountBusinessStatus] = mapped_column(
        enum_column(AccountBusinessStatus),
        default=AccountBusinessStatus.PENDING,
        server_default=AccountBusinessStatus.PENDING.value,
        nullable=False,
    )


class BusinessProfile(UUIDPrimaryKeyMixin, Base):
    """The details of one business; its id identifies the business. A user may
    have several. status is the approval flag."""

    __tablename__ = "business_profiles"
    __table_args__ = (
        # A rejected profile does not hold on to its number, so it can be sent again.
        Index(
            "uq_business_profiles_registration_number",
            "registration_number",
            unique=True,
            postgresql_where=text("status <> 'rejected'"),
        ),
        {"schema": SCHEMA_ACCOUNT},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_type: Mapped[BusinessType] = mapped_column(enum_column(BusinessType), nullable=False)
    business_class: Mapped[BusinessClass] = mapped_column(enum_column(BusinessClass), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100))
    registration_date: Mapped[date] = mapped_column(Date, nullable=False)
    tax_id: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(320))
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False)  # ISO 3166-1 alpha-2
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    lga: Mapped[str | None] = mapped_column(String(100))  # local government area
    postcode: Mapped[str | None] = mapped_column(String(20))
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[ProfileStatus] = mapped_column(
        enum_column(ProfileStatus),
        default=ProfileStatus.PENDING,
        server_default=ProfileStatus.PENDING.value,
        nullable=False,
        index=True,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    entry_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_updated_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ---- Sessions, login events and notifications -----------------------------------------
class UserSession(UUIDPrimaryKeyMixin, Base):
    """A login session, keyed to the Supabase Auth session id in the JWT."""

    __tablename__ = "sessions"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    auth_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "login_events"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True)
    email: Mapped[str | None] = mapped_column(String(320))
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Notification(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    template_code: Mapped[str | None] = mapped_column(String(100))
    channel: Mapped[NotificationChannel] = mapped_column(enum_column(NotificationChannel), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
