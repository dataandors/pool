"""Helpers for reading details of the incoming HTTP request."""

from fastapi import Request

from app.core.config import settings


def get_client_ip(request: Request) -> str | None:
    if settings.TRUST_FORWARDED_FOR:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")
