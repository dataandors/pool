"""Account logic: sign-up and login through Supabase Auth, profiles, sessions
and notifications (including the new-login notification)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import supabase
from app.core.exceptions import AppError, BadRequestError, NotFoundError
from app.core.security import TokenPayload, decode_access_token
from app.modules.account.models import (
    BusinessProfile,
    Notification,
    NotificationChannel,
    ProfileStatus,
    RoleName,
    User,
)
from app.modules.account.repository import (
    BusinessProfileRepository,
    LoginEventRepository,
    NotificationRepository,
    SessionRepository,
    UserRepository,
    UserRoleRepository,
)
from app.modules.account.schemas import (
    BusinessProfileCreate,
    BusinessProfileReview,
    LoginRequest,
    SignUpRequest,
    SignUpResponse,
    TokenResponse,
    UserUpdate,
)

logger = logging.getLogger(__name__)

LOGIN_TEMPLATE_CODE = "account.login_alert"
_DEFAULT_LOGIN_TITLE = "New sign-in to your account"
_DEFAULT_LOGIN_BODY = "We noticed a sign-in from {ip_address} ({user_agent}) at {time}. If this wasn't you, change your password."


class _SafeDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.notifications = NotificationRepository(session)

    async def notify(
        self,
        user_id: uuid.UUID,
        template_code: str,
        context: dict[str, Any],
        *,
        default_title: str,
        default_body: str,
        channel: NotificationChannel = NotificationChannel.IN_APP,
    ) -> Notification:
        """Store a notification rendered from the configured template, or the default text.

        Delivery over email, SMS or push is left to a worker that reads
        account.notifications; hook it in here when a provider is chosen.
        """
        from app.modules.configuration.repository import NotificationTemplateRepository

        template = await NotificationTemplateRepository(self.session).get_active(template_code, channel)
        title = template.subject if template and template.subject else default_title
        body = template.body if template else default_body
        values = _SafeDict(context)
        return await self.notifications.create(
            user_id=user_id,
            template_code=template_code,
            channel=channel,
            title=title.format_map(values),
            body=body.format_map(values),
        )


class AccountService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.roles = UserRoleRepository(session)
        self.sessions = SessionRepository(session)
        self.login_events = LoginEventRepository(session)
        self.notifications = NotificationRepository(session)

    # ---- Profiles ----------------------------------------------------------
    async def ensure_profile(self, user_id: uuid.UUID, email: str | None, **extra: Any) -> User:
        """Return account.users for an auth user, creating it (as a buyer) the first time."""
        user = await self.users.get(user_id)
        if user is None:
            user = User(id=user_id, email=email, **extra)
            self.session.add(user)
            await self.session.flush()
            await self.roles.grant(user_id, RoleName.BUYER)
            await self.session.refresh(user, attribute_names=["roles"])
        return user

    async def profile_from_token(self, payload: TokenPayload) -> User:
        user = await self.users.get(payload.sub)
        if user is None:
            meta = payload.user_metadata
            user = await self.ensure_profile(
                payload.sub, payload.email, first_name=meta.get("first_name"), last_name=meta.get("last_name")
            )
            await self.session.commit()
        return user

    async def update_profile(self, user: User, data: UserUpdate) -> User:
        user = await self.users.update(user, data.model_dump(exclude_unset=True))
        await self.session.commit()
        return user

    # ---- Auth --------------------------------------------------------------
    async def sign_up(self, data: SignUpRequest) -> SignUpResponse:
        result = await supabase.sign_up(data.email, data.password, {"first_name": data.first_name, "last_name": data.last_name})
        # With email confirmation on, Supabase returns the user alone; otherwise a session.
        auth_user = result.get("user") or result
        user_id = uuid.UUID(auth_user["id"])
        await self.ensure_profile(user_id, data.email, first_name=data.first_name, last_name=data.last_name)
        await self.session.commit()
        session = self._token_response(result) if result.get("access_token") else None
        return SignUpResponse(user_id=user_id, email=data.email, session=session)

    async def login(self, data: LoginRequest, ip_address: str | None, user_agent: str | None) -> TokenResponse:
        try:
            result = await supabase.sign_in_with_password(data.email, data.password)
        except AppError as exc:
            await self._record_failed_login(data.email, exc.message, ip_address, user_agent)
            raise

        tokens = self._token_response(result)
        payload = decode_access_token(tokens.access_token)
        user = await self.ensure_profile(payload.sub, payload.email)
        now = datetime.now(UTC)

        if payload.session_id:
            existing = await self.sessions.get_by(auth_session_id=payload.session_id)
            if existing is None:
                await self.sessions.create(
                    user_id=user.id, auth_session_id=payload.session_id, ip_address=ip_address, user_agent=user_agent
                )

        event = await self.login_events.create(
            user_id=user.id, email=data.email, success=True, ip_address=ip_address, user_agent=user_agent
        )
        await NotificationService(self.session).notify(
            user.id,
            LOGIN_TEMPLATE_CODE,
            {"ip_address": ip_address or "unknown", "user_agent": user_agent or "unknown device", "time": now.isoformat()},
            default_title=_DEFAULT_LOGIN_TITLE,
            default_body=_DEFAULT_LOGIN_BODY,
        )
        event.notified_at = now
        await self.session.commit()
        return tokens

    async def refresh(self, refresh_token: str) -> TokenResponse:
        result = await supabase.refresh_session(refresh_token)
        tokens = self._token_response(result)
        payload = decode_access_token(tokens.access_token)
        if payload.session_id:
            existing = await self.sessions.get_by(auth_session_id=payload.session_id)
            if existing is not None:
                existing.last_seen_at = datetime.now(UTC)
                await self.session.commit()
        return tokens

    async def logout(self, access_token: str, payload: TokenPayload, everywhere: bool = False) -> None:
        await supabase.sign_out(access_token, scope="global" if everywhere else "local")
        if everywhere:
            await self.sessions.revoke_all(payload.sub)
        elif payload.session_id:
            existing = await self.sessions.get_by(auth_session_id=payload.session_id)
            if existing is not None:
                existing.revoked_at = datetime.now(UTC)
        await self.session.commit()

    async def revoke_session(self, user: User, session_id: uuid.UUID) -> None:
        user_session = await self.sessions.get(session_id)
        if user_session is None or user_session.user_id != user.id:
            raise NotFoundError("Session not found")
        user_session.revoked_at = datetime.now(UTC)
        await self.session.commit()

    async def mark_notification_read(self, user: User, notification_id: uuid.UUID) -> Notification:
        notification = await self.notifications.get(notification_id)
        if notification is None or notification.user_id != user.id:
            raise NotFoundError("Notification not found")
        notification.read_at = notification.read_at or datetime.now(UTC)
        await self.session.commit()
        return notification

    # ---- Helpers -------------------------------------------------------------
    async def _record_failed_login(self, email: str, reason: str, ip_address: str | None, user_agent: str | None) -> None:
        user = await self.users.get_by_email(email)
        await self.login_events.create(
            user_id=user.id if user else None,
            email=email,
            success=False,
            failure_reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.session.commit()

    @staticmethod
    def _token_response(result: dict[str, Any]) -> TokenResponse:
        return TokenResponse(
            access_token=result["access_token"],
            refresh_token=result["refresh_token"],
            expires_in=result.get("expires_in", 3600),
            user_id=uuid.UUID(result["user"]["id"]),
        )


class BusinessProfileService:
    """A seller enters the details of a business; an admin approves or rejects them.

    The route guards who may call each method (the seller role must already be
    approved before details can be submitted).
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.profiles = BusinessProfileRepository(session)

    async def submit(self, user: User, data: BusinessProfileCreate) -> BusinessProfile:
        profile = await self.profiles.create(user_id=user.id, **data.model_dump())
        await self.session.commit()
        return profile

    async def get_own(self, profile_id: uuid.UUID, user: User) -> BusinessProfile:
        profile = await self.profiles.get(profile_id)
        if profile is None or profile.user_id != user.id:
            raise NotFoundError("Business profile not found")
        return profile

    async def list_profiles(
        self, *, offset: int, limit: int, user_id: uuid.UUID | None = None, status: ProfileStatus | None = None
    ) -> tuple[list[BusinessProfile], int]:
        items = await self.profiles.list(
            offset=offset, limit=limit, order_by=BusinessProfile.entry_date.desc(), user_id=user_id, status=status
        )
        return list(items), await self.profiles.count(user_id=user_id, status=status)

    async def review(self, profile_id: uuid.UUID, review: BusinessProfileReview, reviewer: User) -> BusinessProfile:
        profile = await self.profiles.get_for_update(profile_id)
        if profile is None:
            raise NotFoundError("Business profile not found")
        if profile.status != ProfileStatus.PENDING:
            raise BadRequestError("This business profile has already been decided")
        rejected = review.status == ProfileStatus.REJECTED
        profile = await self.profiles.update(
            profile,
            {
                "status": review.status,
                "reviewed_by": reviewer.id,
                "reviewed_at": datetime.now(UTC),
                "rejection_reason": review.rejection_reason.strip() if rejected else None,
            },
        )
        await self.session.commit()
        return profile
