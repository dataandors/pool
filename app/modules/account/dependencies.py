"""Authentication and authorization dependencies, shared by every module."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.common.dependencies import DbSession
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import TokenPayload, decode_access_token
from app.modules.account.models import ADMIN_ROLES, SELLER_ROLES, RoleName, User, UserStatus
from app.modules.account.repository import SessionRepository
from app.modules.account.services import AccountService

_bearer = HTTPBearer(auto_error=False, description="Supabase Auth access token")


async def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing bearer token")
    return credentials.credentials


AccessToken = Annotated[str, Depends(get_access_token)]


async def get_token_payload(token: AccessToken) -> TokenPayload:
    return decode_access_token(token)


TokenPayloadDep = Annotated[TokenPayload, Depends(get_token_payload)]


async def get_current_user(payload: TokenPayloadDep, db: DbSession) -> User:
    if payload.session_id and await SessionRepository(db).is_revoked(payload.session_id):
        raise UnauthorizedError("Session has been revoked", code="session_revoked")
    user = await AccountService(db).profile_from_token(payload)
    if user.is_deleted:
        raise ForbiddenError("Account has been deleted", code="account_deleted")
    if user.status != UserStatus.ACTIVE:
        raise ForbiddenError(f"Account is {user.status.value}", code="account_inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: RoleName) -> Callable[[User], Awaitable[User]]:
    """Dependency factory: the current user must hold at least one of `roles`.

    super_admin passes every role check.
    """
    allowed = set(roles)

    async def checker(user: CurrentUser) -> User:
        held = user.role_names
        if RoleName.SUPER_ADMIN in held or held & allowed:
            return user
        raise ForbiddenError("You do not have permission to do this", code="insufficient_role")

    return checker


SellerUser = Annotated[User, Depends(require_roles(*SELLER_ROLES))]
AdminUser = Annotated[User, Depends(require_roles(*ADMIN_ROLES))]
# There is no moderator role for now: moderation is done by admins.
ModeratorUser = AdminUser
# Promo ads: reviewing promos and setting promo periods.
AdAdminUser = Annotated[User, Depends(require_roles(RoleName.AD_ADMIN, *ADMIN_ROLES))]
FinanceUser = Annotated[User, Depends(require_roles(RoleName.FINANCE, *ADMIN_ROLES))]
