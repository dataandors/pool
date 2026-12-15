"""Admin tables: the audit trail and the IP allowlist for the admin team."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import SCHEMA_ACCOUNT, SCHEMA_ADMIN, Base, TimestampMixin, UUIDPrimaryKeyMixin


class AuditLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": SCHEMA_ADMIN}

    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), index=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class AdminIPAllowlist(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Addresses or CIDR ranges allowed to call admin endpoints."""

    __tablename__ = "ip_allowlist"
    __table_args__ = {"schema": SCHEMA_ADMIN}

    cidr: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(120))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA_ACCOUNT}.users.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
