import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.common.schemas import ORMModel
from app.modules.account.models import NotificationChannel, RoleName, User, UserStatus


# ---- Auth ---------------------------------------------------------------
class SignUpRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=32)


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
    phone: str | None
    full_name: str | None
    avatar_url: str | None
    status: UserStatus
    last_login_at: datetime | None
    created_at: datetime
    roles: list[RoleName] = []

    @classmethod
    def from_user(cls, user: User) -> UserRead:
        """Build from an ORM user; `roles` becomes the plain role names."""
        data = {name: getattr(user, name) for name in cls.model_fields if name != "roles"}
        return cls(**data, roles=sorted(user.role_names))


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    avatar_url: str | None = None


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
