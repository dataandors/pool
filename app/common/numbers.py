"""Human-readable reference numbers for orders and invoices."""

import secrets
from datetime import UTC, datetime

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, to avoid misreading


def reference_number(prefix: str) -> str:
    """For example ORD-20261215-7KQ2XM. Unique columns catch the rare collision."""
    suffix = "".join(secrets.choice(_ALPHABET) for _ in range(6))
    return f"{prefix}-{datetime.now(UTC):%Y%m%d}-{suffix}"
