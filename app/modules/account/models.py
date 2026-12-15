"""Account tables: user profiles, roles, sessions, login events and notifications.

account.users.id is the same UUID as auth.users.id: Supabase Auth keeps the
credentials, this table keeps everything else about the user.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import auth_schema  # noqa: F401  (registers auth.users for the foreign key)
from app.db.base import SCHEMA_ACCOUNT, Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_column


class UserStatus(enum.StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    LOCKED = "locked"
    DEACTIVATED = "deactivated"


class RoleName(enum.StrEnum):
    BUYER = "buyer"
    SELLER = "seller"
    MODERATOR = "moderator"
    FINANCE = "finance"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


ADMIN_ROLES = frozenset({RoleName.ADMIN, RoleName.SUPER_ADMIN})


class NotificationChannel(enum.StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    SMS = "sms"
    PUSH = "push"


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = {"schema": SCHEMA_ACCOUNT}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    full_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[UserStatus] = mapped_column(
        enum_column(UserStatus), default=UserStatus.ACTIVE, server_default=UserStatus.ACTIVE.value, nullable=False
    )
    status_reason: Mapped[str | None] = mapped_column(Text)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    roles: Mapped[list[UserRole]] = relationship(
        back_populates="user", lazy="selectin", cascade="all, delete-orphan", foreign_keys="UserRole.user_id"
    )

    @property
    def role_names(self) -> set[RoleName]:
        return {r.role for r in self.roles}


class UserRole(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role"), {"schema": SCHEMA_ACCOUNT})

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[RoleName] = mapped_column(enum_column(RoleName), nullable=False)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User] = relationship(back_populates="roles", foreign_keys=[user_id])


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
