"""Generic async repository that module repositories build on."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.db.base import Base


class BaseRepository[ModelT: Base]:
    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _filtered(self, stmt: Select[Any], filters: dict[str, Any]) -> Select[Any]:
        for field, value in filters.items():
            if value is not None:
                stmt = stmt.where(getattr(self.model, field) == value)
        return stmt

    async def get(self, id_: uuid.UUID) -> ModelT | None:
        return await self.session.get(self.model, id_)

    async def get_or_404(self, id_: uuid.UUID) -> ModelT:
        obj = await self.get(id_)
        if obj is None:
            raise NotFoundError(f"{self.model.__name__} not found")
        return obj

    async def get_by(self, **filters: Any) -> ModelT | None:
        stmt = self._filtered(select(self.model), filters)
        return (await self.session.execute(stmt.limit(1))).scalar_one_or_none()

    async def list(self, *, offset: int = 0, limit: int = 50, order_by: Any = None, **filters: Any) -> Sequence[ModelT]:
        stmt = self._filtered(select(self.model), filters)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        elif hasattr(self.model, "created_at"):
            stmt = stmt.order_by(self.model.created_at.desc())  # type: ignore[attr-defined]
        return (await self.session.execute(stmt.offset(offset).limit(limit))).scalars().all()

    async def count(self, **filters: Any) -> int:
        stmt = self._filtered(select(func.count()).select_from(self.model), filters)
        return (await self.session.execute(stmt)).scalar_one()

    async def flush(self) -> None:
        """Flush, turning unique and foreign-key violations into a 409."""
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(f"{self.model.__name__} conflicts with an existing record or references a missing one") from exc

    async def add(self, obj: ModelT) -> ModelT:
        self.session.add(obj)
        await self.flush()
        await self.session.refresh(obj)
        return obj

    async def create(self, **values: Any) -> ModelT:
        return await self.add(self.model(**values))

    async def update(self, obj: ModelT, values: dict[str, Any]) -> ModelT:
        for field, value in values.items():
            setattr(obj, field, value)
        await self.flush()
        await self.session.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        await self.session.delete(obj)
        await self.session.flush()

    async def delete_where(self, **filters: Any) -> None:
        stmt = delete(self.model)
        for field, value in filters.items():
            stmt = stmt.where(getattr(self.model, field) == value)
        await self.session.execute(stmt)
