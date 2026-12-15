"""Column type helpers shared by the module models."""

import enum
from decimal import Decimal

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Numeric
from sqlalchemy.orm import Mapped, mapped_column


def enum_column[E: enum.Enum](enum_cls: type[E]) -> SAEnum:
    """Store an enum as VARCHAR holding its values.

    Native Postgres ENUM types are avoided on purpose: adding a value to them
    needs special migration handling, while a VARCHAR column does not.
    """
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=32,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


# Currency used when a record does not name one. Change it here only.
DEFAULT_CURRENCY = "NGN"

# Money is NUMERIC(18, 2); rates and percentages are NUMERIC(9, 4).
MONEY = Numeric(18, 2)
RATE = Numeric(9, 4)


def money_column(nullable: bool = False, default: Decimal | None = None) -> Mapped[Decimal]:
    return mapped_column(MONEY, nullable=nullable, default=default)
