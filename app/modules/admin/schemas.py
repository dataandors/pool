import ipaddress
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.common.schemas import ORMModel
from app.modules.account.models import RoleName


class ReasonBody(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class OptionalReasonBody(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class RoleGrant(BaseModel):
    role: RoleName
    expires_at: datetime | None = Field(default=None, description="Leave empty for a grant that does not expire")


class AuditLogRead(ORMModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None
    user_agent: str | None
    created_at: datetime


class AuditPurge(BaseModel):
    before: datetime = Field(description="Delete audit entries created before this time")


class AuditPurgeResult(BaseModel):
    deleted: int


class IPAllowlistCreate(BaseModel):
    cidr: str = Field(description="A single address (203.0.113.7) or a range (203.0.113.0/24)")
    label: str | None = Field(default=None, max_length=120)

    @field_validator("cidr")
    @classmethod
    def _valid_network(cls, value: str) -> str:
        try:
            return str(ipaddress.ip_network(value.strip(), strict=False))
        except ValueError as exc:
            raise ValueError("Not a valid IP address or CIDR range") from exc


class IPAllowlistUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class IPAllowlistRead(ORMModel):
    id: uuid.UUID
    cidr: str
    label: str | None
    is_active: bool
    created_by: uuid.UUID | None
    created_at: datetime
