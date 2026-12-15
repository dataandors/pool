"""Async engine and session factory for the Supabase pooler."""

import ssl
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def _ssl_context() -> ssl.SSLContext | bool:
    if settings.DB_SSL_MODE == "disable":
        return False
    ctx = ssl.create_default_context()
    if settings.DB_SSL_MODE == "require":
        # Encrypt without verifying the certificate chain (libpq "require").
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def build_connect_args(transaction_mode: bool) -> dict[str, Any]:
    args: dict[str, Any] = {"ssl": _ssl_context()}
    if transaction_mode:
        # Supavisor transaction mode does not support prepared statements
        # that outlive a transaction, so turn asyncpg's statement cache off
        # and give each statement a unique name.
        args["statement_cache_size"] = 0
        args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid4()}__"
    return args


def build_engine(url: str, transaction_mode: bool) -> AsyncEngine:
    engine_kwargs: dict[str, Any] = {
        "echo": settings.DB_ECHO,
        "pool_pre_ping": True,
        "connect_args": build_connect_args(transaction_mode),
    }
    if transaction_mode:
        # Supavisor does the pooling; holding connections here would only waste them.
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs.update(
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
            pool_recycle=settings.DB_POOL_RECYCLE,
        )
    return create_async_engine(url, **engine_kwargs)


engine: AsyncEngine = build_engine(settings.database_url, settings.DB_POOL_MODE == "transaction")

SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request.

    Services commit explicitly when a unit of work is done, so a failed commit
    surfaces as an error response instead of happening after the response
    has been sent. Anything left uncommitted is rolled back here.
    """
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
