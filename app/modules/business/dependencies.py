"""Business membership checks used by this and other seller-side modules."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.modules.account.models import ADMIN_ROLES, User
from app.modules.business.models import Business, BusinessMember, BusinessStatus, MemberRole
from app.modules.business.repository import BusinessMemberRepository, BusinessRepository

MANAGE_ROLES = (MemberRole.OWNER, MemberRole.MANAGER)
ANY_ROLE = (MemberRole.OWNER, MemberRole.MANAGER, MemberRole.STAFF)


def is_admin(user: User) -> bool:
    return bool(user.role_names & ADMIN_ROLES)


async def require_business_role(
    session: AsyncSession,
    business_id: uuid.UUID,
    user: User,
    roles: tuple[MemberRole, ...] = ANY_ROLE,
    *,
    require_active: bool = False,
) -> Business:
    """Return the business if `user` is a member with one of `roles` (admins always pass).

    With require_active, the business must also be approved and not suspended,
    which is what selling actions (offers, promos) need.
    """
    business = await BusinessRepository(session).get_or_404(business_id)
    if not is_admin(user):
        member: BusinessMember | None = await BusinessMemberRepository(session).get_by(business_id=business_id, user_id=user.id)
        if member is None or member.role not in roles:
            raise ForbiddenError("You are not allowed to manage this business", code="not_business_member")
    if require_active and business.status != BusinessStatus.ACTIVE:
        raise ForbiddenError(f"Business is {business.status.value}", code="business_inactive")
    return business
