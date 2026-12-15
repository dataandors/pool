"""Import every model so Base.metadata knows all tables.

Alembic's env.py and anything that needs the full schema import this module.
When you add a module with models, add its import here.
"""

from app.db import auth_schema  # noqa: F401
from app.db.base import Base
from app.modules.account import models as account_models  # noqa: F401
from app.modules.admin import models as admin_models  # noqa: F401
from app.modules.business import models as business_models  # noqa: F401
from app.modules.commerce import models as commerce_models  # noqa: F401
from app.modules.configuration import models as configuration_models  # noqa: F401
from app.modules.finance import models as finance_models  # noqa: F401
from app.modules.offer import models as offer_models  # noqa: F401
from app.modules.promo import models as promo_models  # noqa: F401
from app.modules.slot import models as slot_models  # noqa: F401

metadata = Base.metadata
