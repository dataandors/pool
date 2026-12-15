from datetime import UTC, datetime

from sqlalchemy import select

from app.common.repository import BaseRepository
from app.modules.promo.models import Promo, PromoExtension, PromoPlacement, PromoStatus


class PromoRepository(BaseRepository[Promo]):
    model = Promo

    async def live(self, placement: PromoPlacement | None, limit: int) -> list[Promo]:
        now = datetime.now(UTC)
        stmt = select(Promo).where(Promo.status == PromoStatus.APPROVED, Promo.starts_at <= now, Promo.ends_at > now)
        if placement:
            stmt = stmt.where(Promo.placement == placement)
        stmt = stmt.order_by(Promo.starts_at.desc()).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())


class PromoExtensionRepository(BaseRepository[PromoExtension]):
    model = PromoExtension
