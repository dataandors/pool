"""Maintenance commands.

    python -m app.cli seed-roles                     insert the system roles (run once per database)
    python -m app.cli grant-role <email> <role>     e.g. the first super_admin
    python -m app.cli expire-reservations            release unpaid slot holds
    python -m app.cli expire-promos                  mark finished promos expired

The user must already exist (signed up through Supabase Auth and called the API once,
or signed up through POST /api/v1/account/auth/signup).
Run the expire-* commands on a schedule (cron, Supabase pg_cron calling an endpoint, etc.).
"""

import asyncio
import sys

from app.db.session import SessionLocal
from app.modules.account.models import RoleName
from app.modules.account.repository import RoleRepository, UserRepository, UserRoleRepository
from app.modules.promo.services import PromoService
from app.modules.slot.services import SlotService


async def seed_roles() -> None:
    async with SessionLocal() as session:
        added = await RoleRepository(session).seed_system_roles()
        await session.commit()
        print(f"Added roles: {', '.join(added)}" if added else "All system roles already exist")


async def grant_role(email: str, role_name: str) -> None:
    role = RoleName(role_name)
    async with SessionLocal() as session:
        user = await UserRepository(session).get_by_email(email)
        if user is None:
            sys.exit(f"No account.users row for {email}. Sign up and call the API once first.")
        roles = UserRoleRepository(session)
        if await roles.get_grant(user.id, role):
            print(f"{email} already has {role.value}")
            return
        await roles.grant(user.id, role)
        await session.commit()
        print(f"Granted {role.value} to {email}")


async def expire_reservations() -> None:
    async with SessionLocal() as session:
        print(f"Released {await SlotService(session).expire_reservations()} reservations")


async def expire_promos() -> None:
    async with SessionLocal() as session:
        print(f"Expired {await PromoService(session).expire_finished()} promos")


def main() -> None:
    match sys.argv[1:]:
        case ["seed-roles"]:
            asyncio.run(seed_roles())
        case ["grant-role", email, role]:
            asyncio.run(grant_role(email, role))
        case ["expire-reservations"]:
            asyncio.run(expire_reservations())
        case ["expire-promos"]:
            asyncio.run(expire_promos())
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
