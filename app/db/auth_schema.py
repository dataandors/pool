"""Read-only mapping of Supabase's auth.users table.

Supabase Auth owns auth.users and stores the credentials there. We declare
only the primary key so account.users can hold a foreign key to it. Alembic
is told to skip the auth schema, so this table is never created or altered.
"""

from sqlalchemy import Column, Table
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import SCHEMA_AUTH, Base

auth_users = Table(
    "users",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema=SCHEMA_AUTH,
    info={"skip_autogenerate": True},
)
