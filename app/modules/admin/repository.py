import uuid
from datetime import datetime

from sqlalchemy import delete, func, select

from app.common.repository import BaseRepository
from app.modules.admin.models import AdminIPAllowlist, AuditLog


class AuditLogRepository(BaseRepository[AuditLog]):
    model = AuditLog

    async def search(
        self,
        *,
        actor_id: uuid.UUID | None,
        action: str | None,
        entity_type: str | None,
        entity_id: str | None,
        since: datetime | None,
        until: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog)
        if actor_id:
            stmt = stmt.where(AuditLog.actor_id == actor_id)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        if since:
            stmt = stmt.where(AuditLog.created_at >= since)
        if until:
            stmt = stmt.where(AuditLog.created_at < until)
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = await self.session.execute(stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit))
        return list(rows.scalars().all()), total

    async def purge_before(self, before: datetime) -> int:
        result = await self.session.execute(delete(AuditLog).where(AuditLog.created_at < before))
        return result.rowcount or 0


class IPAllowlistRepository(BaseRepository[AdminIPAllowlist]):
    model = AdminIPAllowlist

    async def active_cidrs(self) -> list[str]:
        stmt = select(AdminIPAllowlist.cidr).where(AdminIPAllowlist.is_active.is_(True))
        return list((await self.session.execute(stmt)).scalars().all())
