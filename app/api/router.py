"""Route gateway: mounts every module's router under the versioned API prefix.

    /api/v1/account/...        /api/v1/slots/...
    /api/v1/businesses/...     /api/v1/commerce/...
    /api/v1/promos/...         /api/v1/finance/...
    /api/v1/offers/...         /api/v1/configuration/...
                               /api/v1/admin/...

To add a module, import its router and add one entry to MODULE_ROUTES.
"""

from fastapi import APIRouter, Depends

from app.modules.account.routes import router as account_router
from app.modules.admin.dependencies import require_admin_ip
from app.modules.admin.routes import router as admin_router
from app.modules.business.routes import router as business_router
from app.modules.commerce.routes import router as commerce_router
from app.modules.configuration.routes import router as configuration_router
from app.modules.finance.routes import router as finance_router
from app.modules.offer.routes import router as offer_router
from app.modules.promo.routes import router as promo_router
from app.modules.slot.routes import router as slot_router

# (router, URL prefix, OpenAPI tag, extra dependencies for every route in it)
MODULE_ROUTES: list[tuple[APIRouter, str, str, list]] = [
    (account_router, "/account", "Account", []),
    (business_router, "/businesses", "Business", []),
    (promo_router, "/promos", "Promo", []),
    (offer_router, "/offers", "Offer", []),
    (slot_router, "/slots", "Slot", []),
    (commerce_router, "/commerce", "Commerce", []),
    (finance_router, "/finance", "Finance", []),
    (configuration_router, "/configuration", "Configuration", []),
    # The IP check runs before authentication, so blocked addresses learn nothing.
    (admin_router, "/admin", "Admin", [Depends(require_admin_ip)]),
]

api_router = APIRouter()
for router, prefix, tag, dependencies in MODULE_ROUTES:
    api_router.include_router(router, prefix=prefix, tags=[tag], dependencies=dependencies)
