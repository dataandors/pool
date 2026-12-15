import uuid

from sqlalchemy import select

from app.common.repository import BaseRepository
from app.modules.business.models import Business, BusinessDocument, BusinessMember, SellerApplication


class BusinessRepository(BaseRepository[Business]):
    model = Business

    async def list_for_member(self, user_id: uuid.UUID) -> list[Business]:
        stmt = (
            select(Business)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(BusinessMember.user_id == user_id)
            .order_by(Business.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())


class SellerApplicationRepository(BaseRepository[SellerApplication]):
    model = SellerApplication


class BusinessDocumentRepository(BaseRepository[BusinessDocument]):
    model = BusinessDocument


class BusinessMemberRepository(BaseRepository[BusinessMember]):
    model = BusinessMember
