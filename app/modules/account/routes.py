import uuid

from fastapi import APIRouter, Request, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.core.request import get_client_ip, get_user_agent
from app.modules.account.dependencies import AccessToken, CurrentUser, TokenPayloadDep
from app.modules.account.schemas import (
    LoginEventRead,
    LoginRequest,
    NotificationRead,
    RefreshRequest,
    SessionRead,
    SignUpRequest,
    SignUpResponse,
    TokenResponse,
    UserRead,
    UserUpdate,
)
from app.modules.account.services import AccountService

router = APIRouter()


# ---- Auth ---------------------------------------------------------------
@router.post("/auth/signup", response_model=SignUpResponse, status_code=status.HTTP_201_CREATED)
async def sign_up(data: SignUpRequest, db: DbSession) -> SignUpResponse:
    return await AccountService(db).sign_up(data)


@router.post("/auth/login", response_model=TokenResponse)
async def login(data: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    return await AccountService(db).login(data, get_client_ip(request), get_user_agent(request))


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, db: DbSession) -> TokenResponse:
    return await AccountService(db).refresh(data.refresh_token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(token: AccessToken, payload: TokenPayloadDep, db: DbSession, everywhere: bool = False) -> None:
    await AccountService(db).logout(token, payload, everywhere=everywhere)


# ---- Profile ------------------------------------------------------------
@router.get("/me", response_model=UserRead)
async def get_me(user: CurrentUser) -> UserRead:
    return UserRead.from_user(user)


@router.patch("/me", response_model=UserRead)
async def update_me(data: UserUpdate, user: CurrentUser, db: DbSession) -> UserRead:
    return UserRead.from_user(await AccountService(db).update_profile(user, data))


# ---- Sessions -------------------------------------------------------------
@router.get("/me/sessions", response_model=list[SessionRead])
async def list_sessions(user: CurrentUser, db: DbSession) -> list[SessionRead]:
    sessions = await AccountService(db).sessions.list_active(user.id)
    return [SessionRead.model_validate(s) for s in sessions]


@router.delete("/me/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(session_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await AccountService(db).revoke_session(user, session_id)


@router.get("/me/login-history", response_model=Page[LoginEventRead])
async def login_history(user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[LoginEventRead]:
    repo = AccountService(db).login_events
    items = await repo.list(offset=page.offset, limit=page.limit, user_id=user.id)
    total = await repo.count(user_id=user.id)
    return Page(items=[LoginEventRead.model_validate(i) for i in items], total=total, **page.model_dump())


# ---- Notifications ----------------------------------------------------------
@router.get("/me/notifications", response_model=Page[NotificationRead])
async def list_notifications(user: CurrentUser, db: DbSession, page: PaginationDep) -> Page[NotificationRead]:
    repo = AccountService(db).notifications
    items = await repo.list(offset=page.offset, limit=page.limit, user_id=user.id)
    total = await repo.count(user_id=user.id)
    return Page(items=[NotificationRead.model_validate(i) for i in items], total=total, **page.model_dump())


@router.post("/me/notifications/{notification_id}/read", response_model=NotificationRead)
async def mark_notification_read(notification_id: uuid.UUID, user: CurrentUser, db: DbSession) -> NotificationRead:
    return NotificationRead.model_validate(await AccountService(db).mark_notification_read(user, notification_id))
