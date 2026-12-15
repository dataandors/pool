"""Thin async client for the Supabase Auth (GoTrue) REST API.

Credentials live in auth.users and are managed only through Supabase Auth.
The account module calls these functions to sign people up, log them in,
refresh and revoke sessions; the admin module uses the admin endpoints to
ban and unban users.
"""

import uuid
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import BadRequestError, UnauthorizedError, UpstreamError

_TIMEOUT = httpx.Timeout(10.0)


def _auth_url(path: str) -> str:
    return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1{path}"


def _headers(*, access_token: str | None = None, service_role: bool = False) -> dict[str, str]:
    key = settings.SUPABASE_SERVICE_ROLE_KEY if service_role else settings.SUPABASE_ANON_KEY
    return {
        "apikey": key,
        "Authorization": f"Bearer {access_token or key}",
        "Content-Type": "application/json",
    }


async def _request(method: str, path: str, *, headers: dict[str, str], **kwargs: Any) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.request(method, _auth_url(path), headers=headers, **kwargs)
    except httpx.HTTPError as exc:
        raise UpstreamError("Supabase Auth is unreachable") from exc

    if response.status_code in (400, 422):
        raise BadRequestError(_error_message(response), code="auth_rejected")
    if response.status_code in (401, 403):
        raise UnauthorizedError(_error_message(response), code="auth_rejected")
    if response.status_code >= 400:
        raise UpstreamError(_error_message(response))
    return response.json() if response.content else {}


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text or "Supabase Auth error"
    return body.get("msg") or body.get("error_description") or body.get("message") or "Supabase Auth error"


async def sign_up(email: str, password: str, user_metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return await _request(
        "POST", "/signup", headers=_headers(), json={"email": email, "password": password, "data": user_metadata or {}}
    )


async def sign_in_with_password(email: str, password: str) -> dict[str, Any]:
    return await _request(
        "POST", "/token", headers=_headers(), params={"grant_type": "password"}, json={"email": email, "password": password}
    )


async def refresh_session(refresh_token: str) -> dict[str, Any]:
    return await _request(
        "POST", "/token", headers=_headers(), params={"grant_type": "refresh_token"}, json={"refresh_token": refresh_token}
    )


async def sign_out(access_token: str, scope: str = "local") -> None:
    await _request("POST", "/logout", headers=_headers(access_token=access_token), params={"scope": scope})


def _storage_url(path: str) -> str:
    return f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1{path}"


async def storage_upload(path: str, content: bytes, content_type: str | None) -> None:
    """Upload a private file to the documents bucket with the service role key."""
    headers = _headers(service_role=True)
    headers["Content-Type"] = content_type or "application/octet-stream"
    headers["x-upsert"] = "false"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
            response = await client.post(
                _storage_url(f"/object/{settings.SUPABASE_STORAGE_BUCKET}/{path}"), headers=headers, content=content
            )
    except httpx.HTTPError as exc:
        raise UpstreamError("Supabase Storage is unreachable") from exc
    if response.status_code >= 400:
        raise UpstreamError(_error_message(response))


async def storage_signed_url(path: str, expires_in: int = 300) -> str:
    """Return a short-lived URL for viewing a private file."""
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.post(
                _storage_url(f"/object/sign/{settings.SUPABASE_STORAGE_BUCKET}/{path}"),
                headers=_headers(service_role=True),
                json={"expiresIn": expires_in},
            )
    except httpx.HTTPError as exc:
        raise UpstreamError("Supabase Storage is unreachable") from exc
    if response.status_code >= 400:
        raise UpstreamError(_error_message(response))
    signed = response.json().get("signedURL") or response.json().get("signedUrl")
    return _storage_url(signed) if signed and signed.startswith("/") else signed


async def admin_set_ban(user_id: uuid.UUID, ban_duration: str) -> dict[str, Any]:
    """Ban a user in Supabase Auth. Use "none" to lift a ban, or a duration such as "876000h"."""
    return await _request(
        "PUT", f"/admin/users/{user_id}", headers=_headers(service_role=True), json={"ban_duration": ban_duration}
    )
