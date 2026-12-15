"""Alembic environment for the Supabase database.

* Connects with settings.migration_database_url: the Supabase *session*
  pooler (port 5432), since DDL needs a stable session.
* Covers only this app's schemas (account, business, ...). Supabase's own
  schemas (auth, storage, public, ...) are never compared or changed.
* Keeps the alembic_version table in the account schema.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.config import settings
from app.db.base import APP_SCHEMAS, SCHEMA_ACCOUNT
from app.db.models import metadata
from app.db.session import build_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = metadata
VERSION_TABLE_SCHEMA = SCHEMA_ACCOUNT


def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
    """Reflect only our schemas, so autogenerate never touches Supabase's."""
    if type_ == "schema":
        return name in APP_SCHEMAS
    return True


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Skip tables declared only to be referenced, such as auth.users."""
    return not (type_ == "table" and obj.info.get("skip_autogenerate"))


def _configure(**kwargs) -> None:
    context.configure(
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        version_table_schema=VERSION_TABLE_SCHEMA,
        compare_type=True,
        compare_server_default=True,
        **kwargs,
    )


def run_migrations_offline() -> None:
    """Write SQL to stdout instead of running it: alembic upgrade head --sql."""
    _configure(url=settings.migration_database_url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    # The version table is created first, so its schema must exist before it.
    context.get_context().impl.static_output(f'CREATE SCHEMA IF NOT EXISTS "{VERSION_TABLE_SCHEMA}";\n')
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    # The version table lives in the account schema, so make sure it exists
    # before Alembic looks for alembic_version.
    connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{VERSION_TABLE_SCHEMA}"'))
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = build_engine(settings.migration_database_url, transaction_mode=False)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
