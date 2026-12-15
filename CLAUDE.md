# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A FastAPI API for a marketplace built around **bulk buying** (buyers share an offer by taking slots) and **solo buying**. It runs on Supabase: Supabase Auth holds credentials (`auth.users`), Postgres is reached through the Supabase pooler (Supavisor), and business documents go to Supabase Storage. `mainprompt.md` is the original brief.

## Environment

The platform is Windows. `bulk/` is the Python **3.15** venv; it ignores itself, so never put source in it. Use the venv's interpreter directly, or activate it first:

```powershell
.\bulk\Scripts\Activate.ps1      # PowerShell
```
```bash
source bulk/Scripts/activate     # Git Bash
```

Configuration lives in **`app/.env`** (gitignored). Copy `app/.env.example` to it and fill in the placeholders before running anything. `config.py` finds the file by absolute path, so it works from any working directory, and real environment variables override it. `app/core/config.py` has no defaults for secrets or connection details. Importing the app fails with a list of what to fix if a required value is missing or still holds a `<placeholder>`. Tests get dummy values from `tests/conftest.py`.

## Commands

```bash
bulk/Scripts/python.exe -m pip install -r requirements-dev.txt   # install (runtime + pytest + ruff)
bulk/Scripts/uvicorn.exe app.main:app --reload                   # run; docs at /docs
bulk/Scripts/python.exe -m pytest                                # all tests
bulk/Scripts/python.exe -m pytest tests/test_smoke.py::test_health   # one test
bulk/Scripts/ruff.exe check app alembic && bulk/Scripts/ruff.exe format app alembic/env.py   # lint + format

bulk/Scripts/alembic.exe upgrade head                            # apply migrations
bulk/Scripts/alembic.exe revision --autogenerate -m "describe change"   # new migration (needs DB)
bulk/Scripts/alembic.exe upgrade head --sql                      # print SQL without a DB

bulk/Scripts/python.exe -m app.cli grant-role <email> super_admin   # bootstrap the first admin
bulk/Scripts/python.exe -m app.cli expire-reservations              # run on a schedule
bulk/Scripts/python.exe -m app.cli expire-promos                    # run on a schedule
```

The current tests need no database; anything that hits Postgres has to be tested against a real one.

## Architecture

- `app/main.py` builds the app; `app/api/router.py` is the route gateway that mounts every module under `/api/v1/<prefix>`. A new module needs one entry in `MODULE_ROUTES` and one import in `app/db/models.py`.
- `app/modules/<module>/` has `models.py`, `schemas.py`, `repository.py`, `services.py` and `routes.py`, plus `dependencies.py` where the module exports guards others reuse. Routes stay thin; services hold the rules.
- **One Postgres schema per module** (`account`, `business`, `configuration`, `offer`, `promo`, `slot`, `commerce`, `finance`, `admin`; list in `app/db/base.py`). Cross-module foreign keys are spelled out as strings (`"account.users.id"`).
- `account.users.id` **is** `auth.users.id` (FK, cascade). `app/db/auth_schema.py` declares `auth.users` only so the FK resolves; Alembic skips it. The profile row is created on sign-up or on the first authenticated request (`AccountService.profile_from_token`).
- Auth: Supabase issues JWTs; `app/core/security.py` verifies them with JWKS, or with HS256 if `SUPABASE_JWT_SECRET` is set. Login/sign-up/refresh/logout go through Supabase Auth's REST API (`app/core/supabase.py`). Role guards: `CurrentUser`, `SellerUser`, `ModeratorUser`, `FinanceUser`, `AdminUser` in `account/dependencies.py`; business membership checks use `require_business_role` in `business/dependencies.py`. Admin routes also pass an IP allowlist check.
- **Transactions:** `get_db` does not commit. Each service method calls `await self.session.commit()` when its unit of work is done. Helpers meant to be composed (`SlotService.confirm`, `release_*`, `FinanceService.process_refund`) say "does not commit". Repositories turn integrity errors into 409s on flush.
- **Slots and money:** changing `offer.slots_taken` always locks the offer row (`OfferRepository.get_for_update`). Flow: cart -> `commerce/checkout` (reserves slots, creates one order per business) -> `finance/payments` -> webhook or manual confirmation -> slots confirmed, commission and double-entry ledger lines written, paid invoice issued. Refunds reverse the ledger pro rata.
- Enums are stored as VARCHAR (`enum_column` in `app/db/types.py`), never native Postgres enums, so adding a value needs no special migration. Money is `NUMERIC(18,2)`; `DEFAULT_CURRENCY` lives in `app/db/types.py`.

## Database and migrations

- The API connects through the **transaction pooler** (port 6543): `NullPool`, and asyncpg's prepared-statement cache is turned off (`app/db/session.py`). Alembic always uses the **session pooler** (port 5432) or `MIGRATION_DATABASE_URL`.
- `alembic/env.py` compares only the app schemas, never Supabase's own, and keeps `alembic_version` in the `account` schema.
- `0001` was built from the model metadata without a database. Before trusting autogenerate for later changes, run `alembic upgrade head` on a fresh database and confirm `alembic revision --autogenerate` comes out empty.
- The module schemas are not exposed through Supabase's Data API (PostgREST), so RLS is not set up; all access goes through this API with the pooler's `postgres` user. If a schema is ever exposed, enable RLS on it first.

## Not built yet

The payment provider (`finance/gateway.py` has a manual stand-in), delivery of email/SMS/push notifications (rows are written to `account.notifications`), seller payouts, and a scheduler for the `expire-*` commands.
