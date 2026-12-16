"""Admin endpoints. Every route needs an admin role and an allowlisted IP."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.models import RoleName, UserStatus
from app.modules.account.schemas import LoginEventRead, UserRead
from app.modules.account.services import AccountService
from app.modules.admin.dependencies import Admin
from app.modules.admin.schemas import (
    AuditLogRead,
    AuditPurge,
    AuditPurgeResult,
    IPAllowlistCreate,
    IPAllowlistRead,
    IPAllowlistUpdate,
    OptionalReasonBody,
    ReasonBody,
    RoleGrant,
)
from app.modules.admin.services import AdminService
from app.modules.business.models import BusinessStatus
from app.modules.business.schemas import BusinessRead

router = APIRouter()


# ---- User accounts ----------------------------------------------------------------------
@router.get("/users", response_model=Page[UserRead])
async def search_users(
    _: Admin,
    db: DbSession,
    page: PaginationDep,
    q: str | None = None,
    status_filter: UserStatus | None = None,
    role: RoleName | None = None,
) -> Page[UserRead]:
    users, total = await AdminService(db).users.search(
        query=q, status=status_filter, role=role, offset=page.offset, limit=page.limit
    )
    return Page(items=[UserRead.from_user(u) for u in users], total=total, **page.model_dump())


@router.get("/users/{user_id}", response_model=UserRead)
async def get_user(user_id: uuid.UUID, _: Admin, db: DbSession) -> UserRead:
    return UserRead.from_user(await AdminService(db).users.get_or_404(user_id))


@router.get("/users/{user_id}/login-history", response_model=Page[LoginEventRead])
async def user_login_history(user_id: uuid.UUID, _: Admin, db: DbSession, page: PaginationDep) -> Page[LoginEventRead]:
    repo = AccountService(db).login_events
    items = await repo.list(offset=page.offset, limit=page.limit, user_id=user_id)
    return Page(
        items=[LoginEventRead.model_validate(i) for i in items], total=await repo.count(user_id=user_id), **page.model_dump()
    )


@router.post("/users/{user_id}/suspend", response_model=UserRead)
async def suspend_user(user_id: uuid.UUID, data: ReasonBody, admin: Admin, db: DbSession, request: Request) -> UserRead:
    user = await AdminService(db, request).set_user_status(user_id, UserStatus.SUSPENDED, data.reason, admin)
    return UserRead.from_user(user)


@router.post("/users/{user_id}/lock", response_model=UserRead)
async def lock_user(user_id: uuid.UUID, data: ReasonBody, admin: Admin, db: DbSession, request: Request) -> UserRead:
    user = await AdminService(db, request).set_user_status(user_id, UserStatus.LOCKED, data.reason, admin)
    return UserRead.from_user(user)


@router.post("/users/{user_id}/unlock", response_model=UserRead)
async def unlock_user(user_id: uuid.UUID, data: OptionalReasonBody, admin: Admin, db: DbSession, request: Request) -> UserRead:
    """Lift a suspension or lock."""
    user = await AdminService(db, request).set_user_status(user_id, UserStatus.ACTIVE, data.reason, admin)
    return UserRead.from_user(user)


@router.post("/users/{user_id}/roles", response_model=UserRead)
async def grant_role(user_id: uuid.UUID, data: RoleGrant, admin: Admin, db: DbSession, request: Request) -> UserRead:
    return UserRead.from_user(await AdminService(db, request).grant_role(user_id, data.role, admin, data.expires_at))


@router.delete("/users/{user_id}/roles/{role}", response_model=UserRead)
async def revoke_role(user_id: uuid.UUID, role: RoleName, admin: Admin, db: DbSession, request: Request) -> UserRead:
    return UserRead.from_user(await AdminService(db, request).revoke_role(user_id, role, admin))


# ---- Sellers -----------------------------------------------------------------------------------
@router.post("/businesses/{business_id}/suspend", response_model=BusinessRead)
async def suspend_business(
    business_id: uuid.UUID, data: ReasonBody, admin: Admin, db: DbSession, request: Request
) -> BusinessRead:
    business = await AdminService(db, request).set_business_status(business_id, BusinessStatus.SUSPENDED, data.reason, admin)
    return BusinessRead.model_validate(business)


@router.post("/businesses/{business_id}/unlock", response_model=BusinessRead)
async def unlock_business(
    business_id: uuid.UUID, data: OptionalReasonBody, admin: Admin, db: DbSession, request: Request
) -> BusinessRead:
    business = await AdminService(db, request).set_business_status(business_id, BusinessStatus.ACTIVE, data.reason, admin)
    return BusinessRead.model_validate(business)


# ---- Audit trail -----------------------------------------------------------------------------------
@router.get("/audit-logs", response_model=Page[AuditLogRead])
async def audit_logs(
    _: Admin,
    db: DbSession,
    page: PaginationDep,
    actor_id: uuid.UUID | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Page[AuditLogRead]:
    items, total = await AdminService(db).audit.logs.search(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        since=since,
        until=until,
        offset=page.offset,
        limit=page.limit,
    )
    return Page(items=[AuditLogRead.model_validate(i) for i in items], total=total, **page.model_dump())


@router.post("/audit-logs/purge", response_model=AuditPurgeResult)
async def purge_audit_logs(data: AuditPurge, admin: Admin, db: DbSession, request: Request) -> AuditPurgeResult:
    """Retention clean-up (super admin only). The purge itself is logged."""
    return AuditPurgeResult(deleted=await AdminService(db, request).purge_audit(data.before, admin))


# ---- IP settings for the admin team -------------------------------------------------------------------
@router.get("/ip-allowlist", response_model=list[IPAllowlistRead])
async def list_ip_allowlist(_: Admin, db: DbSession) -> list[IPAllowlistRead]:
    return [IPAllowlistRead.model_validate(e) for e in await AdminService(db).allowlist.list(limit=500)]


@router.post("/ip-allowlist", response_model=IPAllowlistRead, status_code=status.HTTP_201_CREATED)
async def add_ip(data: IPAllowlistCreate, admin: Admin, db: DbSession, request: Request) -> IPAllowlistRead:
    return IPAllowlistRead.model_validate(await AdminService(db, request).add_ip(data, admin))


@router.patch("/ip-allowlist/{entry_id}", response_model=IPAllowlistRead)
async def update_ip(
    entry_id: uuid.UUID, data: IPAllowlistUpdate, admin: Admin, db: DbSession, request: Request
) -> IPAllowlistRead:
    return IPAllowlistRead.model_validate(await AdminService(db, request).update_ip(entry_id, data, admin))


@router.delete("/ip-allowlist/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_ip(entry_id: uuid.UUID, admin: Admin, db: DbSession, request: Request) -> None:
    await AdminService(db, request).remove_ip(entry_id, admin)
