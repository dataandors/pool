"""Admin access guard: an admin role plus, when enabled, an allowlisted IP."""

import ipaddress
from typing import Annotated

from fastapi import Depends, Request

from app.common.dependencies import DbSession
from app.core.config import settings
from app.core.exceptions import ForbiddenError
from app.core.request import get_client_ip
from app.modules.account.dependencies import AdminUser
from app.modules.account.models import User
from app.modules.admin.repository import IPAllowlistRepository


async def require_admin_ip(request: Request, db: DbSession) -> None:
    """Reject admin calls from addresses outside admin.ip_allowlist.

    While the allowlist is empty every address is accepted, so the first admin
    can sign in and add one. Add an entry before going live.
    """
    if not settings.ADMIN_IP_ALLOWLIST_ENABLED:
        return
    cidrs = await IPAllowlistRepository(db).active_cidrs()
    if not cidrs:
        return
    ip = get_client_ip(request)
    try:
        address = ipaddress.ip_address(ip) if ip else None
    except ValueError:
        address = None
    if address is None or not any(address in ipaddress.ip_network(c, strict=False) for c in cidrs):
        raise ForbiddenError("Admin access is not allowed from this address", code="ip_not_allowed")


async def get_admin(user: AdminUser, _: Annotated[None, Depends(require_admin_ip)]) -> User:
    return user


Admin = Annotated[User, Depends(get_admin)]
