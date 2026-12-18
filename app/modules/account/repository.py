import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update

from app.common.repository import BaseRepository
from app.modules.account.models import (
    SYSTEM_ROLES,
    AccountBusiness,
    BusinessProfile,
    BuyerContact,
    LoginEvent,
    Notification,
    Permission,
    Role,
    RoleName,
    RolePermission,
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
            stmt = stmt.where(or_(User.email.ilike(like), User.first_name.ilike(like), User.last_name.ilike(like)))
        if status:
            stmt = stmt.where(User.status == status)
        if role:
            stmt = stmt.where(User.roles.any(UserRole.role.has(Role.name == role)))
        total = (await self.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await self.session.execute(stmt.order_by(User.registered_at.desc()).offset(offset).limit(limit))).scalars().all()
        return list(rows), total


class BuyerContactRepository(BaseRepository[BuyerContact]):
    model = BuyerContact


class RoleRepository(BaseRepository[Role]):
    model = Role

    async def get_by_name(self, name: RoleName) -> Role:
        """The role row for `name`; a missing system role means the roles were never seeded."""
        role = await self.get_by(name=name)
        if role is None:
            raise RuntimeError(f"Role {name.value} is missing; run `python -m app.cli seed-roles`")
        return role

    async def seed_system_roles(self) -> list[RoleName]:
        """Insert any missing SYSTEM_ROLES (does not commit). Returns the names added."""
        existing = set((await self.session.execute(select(Role.name))).scalars().all())
        added = [name for name in SYSTEM_ROLES if name not in existing]
        for name in added:
            scope, requires_mfa = SYSTEM_ROLES[name]
            self.session.add(Role(name=name, scope_type=scope, requires_mfa=requires_mfa))
        await self.flush()
        return added


class UserRoleRepository(BaseRepository[UserRole]):
    model = UserRole

    async def get_grant(self, user_id: uuid.UUID, name: RoleName) -> UserRole | None:
        stmt = select(UserRole).join(Role).where(UserRole.user_id == user_id, Role.name == name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def grant(
        self,
        user_id: uuid.UUID,
        name: RoleName,
        *,
        granted_by: uuid.UUID | None = None,
        expires_at: datetime | None = None,
    ) -> UserRole:
        """Grant `name` to the user, or return the existing grant (does not commit)."""
        existing = await self.get_grant(user_id, name)
        if existing is not None:
            return existing
        role = await RoleRepository(self.session).get_by_name(name)
        return await self.create(user_id=user_id, role_key=role.role_key, granted_by=granted_by, expires_at=expires_at)


class PermissionRepository(BaseRepository[Permission]):
    model = Permission


class RolePermissionRepository(BaseRepository[RolePermission]):
    model = RolePermission


class AccountBusinessRepository(BaseRepository[AccountBusiness]):
    model = AccountBusiness


class BusinessProfileRepository(BaseRepository[BusinessProfile]):
    model = BusinessProfile

    async def get_for_update(self, profile_id: uuid.UUID) -> BusinessProfile | None:
        """Lock the row, so two reviewers cannot both decide it."""
        return await self.session.get(BusinessProfile, profile_id, with_for_update=True)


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
