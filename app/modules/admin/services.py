"""Administration: user and seller moderation, roles, the audit trail and IP settings.

Every change made here is written to admin.audit_logs.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import supabase
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.request import get_client_ip, get_user_agent
from app.modules.account.models import ADMIN_ROLES, RoleName, User, UserRole, UserStatus
from app.modules.account.repository import SessionRepository, UserRepository, UserRoleRepository
from app.modules.admin.models import AdminIPAllowlist, AuditLog
from app.modules.admin.repository import AuditLogRepository, IPAllowlistRepository
from app.modules.admin.schemas import IPAllowlistCreate, IPAllowlistUpdate
from app.modules.business.models import Business, BusinessStatus
from app.modules.business.repository import BusinessRepository

# Supabase Auth ban length for suspended/locked users: effectively until lifted.
_BAN_FOREVER = "876000h"


class AuditService:
    def __init__(self, session: AsyncSession) -> None:
        self.logs = AuditLogRepository(session)

    async def record(
        self,
        actor: User | None,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | str | None,
        details: dict[str, Any] | None = None,
        request: Request | None = None,
    ) -> AuditLog:
        """Add an audit entry to the current transaction (the caller commits)."""
        return await self.logs.create(
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            details=details,
            ip_address=get_client_ip(request) if request else None,
            user_agent=get_user_agent(request) if request else None,
        )


class AdminService:
    def __init__(self, session: AsyncSession, request: Request | None = None) -> None:
        self.session = session
        self.request = request
        self.users = UserRepository(session)
        self.roles = UserRoleRepository(session)
        self.businesses = BusinessRepository(session)
        self.allowlist = IPAllowlistRepository(session)
        self.audit = AuditService(session)

    async def _audit(self, actor: User, action: str, entity_type: str, entity_id: Any, **details: Any) -> None:
        await self.audit.record(actor, action, entity_type, entity_id, details or None, self.request)

    # ---- Users ---------------------------------------------------------------------------
    async def _target_user(self, user_id: uuid.UUID, actor: User) -> User:
        target = await self.users.get_or_404(user_id)
        if target.id == actor.id:
            raise BadRequestError("You cannot do this to your own account")
        if RoleName.SUPER_ADMIN in target.role_names and RoleName.SUPER_ADMIN not in actor.role_names:
            raise ForbiddenError("Only a super admin can manage another super admin")
        return target

    async def set_user_status(self, user_id: uuid.UUID, status: UserStatus, reason: str | None, actor: User) -> User:
        """Suspend, lock or reactivate a user, in this database and in Supabase Auth."""
        target = await self._target_user(user_id, actor)
        if target.status == status:
            raise ConflictError(f"User is already {status.value}")
        previous = target.status
        target.status = status
        if status == UserStatus.ACTIVE:
            await supabase.admin_set_ban(target.id, "none")
        else:
            await SessionRepository(self.session).revoke_all(target.id)
            await supabase.admin_set_ban(target.id, _BAN_FOREVER)
        await self._audit(actor, f"user.{status.value}", "user", target.id, previous=previous.value, reason=reason)
        await self.session.commit()
        await self.session.refresh(target)
        return target

    async def grant_role(self, user_id: uuid.UUID, role: RoleName, actor: User, expires_at: datetime | None = None) -> User:
        self._check_role_authority(role, actor)
        target = await self.users.get_or_404(user_id)
        if role in target.role_names:
            raise ConflictError(f"User already has the {role.value} role")
        # An expired grant of the same role is renewed rather than duplicated.
        grant = await self.roles.get_grant(target.id, role)
        if grant is not None:
            grant.granted_by, grant.expires_at = actor.id, expires_at
        else:
            await self.roles.grant(target.id, role, granted_by=actor.id, expires_at=expires_at)
        details = {"role": role.value} | ({"expires_at": expires_at.isoformat()} if expires_at else {})
        await self._audit(actor, "role.grant", "user", target.id, **details)
        await self.session.commit()
        await self.session.refresh(target, attribute_names=["roles"])
        return target

    async def revoke_role(self, user_id: uuid.UUID, role: RoleName, actor: User) -> User:
        self._check_role_authority(role, actor)
        target = await self._target_user(user_id, actor)
        grant: UserRole | None = await self.roles.get_grant(target.id, role)
        if grant is None:
            raise NotFoundError(f"User does not have the {role.value} role")
        await self.roles.delete(grant)
        await self._audit(actor, "role.revoke", "user", target.id, role=role.value)
        await self.session.commit()
        await self.session.refresh(target, attribute_names=["roles"])
        return target

    @staticmethod
    def _check_role_authority(role: RoleName, actor: User) -> None:
        if role in ADMIN_ROLES and RoleName.SUPER_ADMIN not in actor.role_names:
            raise ForbiddenError("Only a super admin can grant or revoke admin roles")

    # ---- Sellers ------------------------------------------------------------------------------
    async def set_business_status(
        self, business_id: uuid.UUID, status: BusinessStatus, reason: str | None, actor: User
    ) -> Business:
        business = await self.businesses.get_or_404(business_id)
        allowed = {
            BusinessStatus.SUSPENDED: {BusinessStatus.ACTIVE},
            BusinessStatus.ACTIVE: {BusinessStatus.SUSPENDED},
        }[status]
        if business.status not in allowed:
            raise BadRequestError(f"Cannot move a {business.status.value} business to {status.value}")
        previous = business.status
        business.status = status
        business.status_reason = reason
        await self._audit(actor, f"business.{status.value}", "business", business.id, previous=previous.value, reason=reason)
        await self.session.commit()
        await self.session.refresh(business)
        return business

    # ---- Audit trail -------------------------------------------------------------------------------
    async def purge_audit(self, before: datetime, actor: User) -> int:
        if RoleName.SUPER_ADMIN not in actor.role_names:
            raise ForbiddenError("Only a super admin can purge the audit trail")
        if before > datetime.now(UTC):
            raise BadRequestError("'before' must be in the past")
        deleted = await self.audit.logs.purge_before(before)
        # The purge itself is recorded, so it is never silent.
        await self._audit(actor, "audit.purge", "audit_log", None, before=before.isoformat(), deleted=deleted)
        await self.session.commit()
        return deleted

    # ---- IP allowlist ---------------------------------------------------------------------------------
    async def add_ip(self, data: IPAllowlistCreate, actor: User) -> AdminIPAllowlist:
        entry = await self.allowlist.create(cidr=data.cidr, label=data.label, created_by=actor.id)
        await self._audit(actor, "ip_allowlist.add", "ip_allowlist", entry.id, cidr=entry.cidr)
        await self.session.commit()
        return entry

    async def update_ip(self, entry_id: uuid.UUID, data: IPAllowlistUpdate, actor: User) -> AdminIPAllowlist:
        entry = await self.allowlist.update(await self.allowlist.get_or_404(entry_id), data.model_dump(exclude_unset=True))
        await self._audit(actor, "ip_allowlist.update", "ip_allowlist", entry.id, **data.model_dump(exclude_unset=True))
        await self.session.commit()
        return entry

    async def remove_ip(self, entry_id: uuid.UUID, actor: User) -> None:
        entry = await self.allowlist.get_or_404(entry_id)
        await self.allowlist.delete(entry)
        await self._audit(actor, "ip_allowlist.remove", "ip_allowlist", entry_id, cidr=entry.cidr)
        await self.session.commit()
