import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update

from app.common.repository import BaseRepository
from app.modules.account.models import (
    LoginEvent,
    Notification,
    RoleName,
    User,
    UserRole,
    UserSession,
    UserStatus,
)


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(func.lower(User.email) == email.lower())
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search(
        self,
        *,
        query: str | None,
        status: UserStatus | None,
        role: RoleName | None,
        offset: int,
        limit: int,
    ) -> tuple[list[User], int]:
        stmt = select(User)
        if query:
            like = f"%{query}%"
            stmt = stmt.where(or_(User.email.ilike(like), User.full_name.ilike(like), User.phone.ilike(like)))
        if status:
            stmt = stmt.where(User.status == status)
        if role:
            stmt = stmt.where(User.roles.any(UserRole.role == role))
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await self.session.execute(stmt.order_by(User.created_at.desc()).offset(offset).limit(limit))).scalars().all()
        return list(rows), total


class UserRoleRepository(BaseRepository[UserRole]):
    model = UserRole


class SessionRepository(BaseRepository[UserSession]):
    model = UserSession

    async def is_revoked(self, auth_session_id: uuid.UUID) -> bool:
        stmt = select(UserSession.revoked_at).where(UserSession.auth_session_id == auth_session_id)
        revoked_at = (await self.session.execute(stmt)).scalar_one_or_none()
        return revoked_at is not None

    async def list_active(self, user_id: uuid.UUID) -> list[UserSession]:
        stmt = (
            select(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .order_by(UserSession.last_seen_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def revoke_all(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )


class LoginEventRepository(BaseRepository[LoginEvent]):
    model = LoginEvent


class NotificationRepository(BaseRepository[Notification]):
    model = Notification
