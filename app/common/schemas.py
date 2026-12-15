"""Pydantic building blocks shared by every module."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Response model that can be built straight from an ORM object."""

    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: Sequence[T]
    total: int
    offset: int
    limit: int


class Message(BaseModel):
    detail: str


class Pagination(BaseModel):
    offset: int = 0
    limit: int = 50


def pagination_params(
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Pagination:
    return Pagination(offset=offset, limit=limit)
