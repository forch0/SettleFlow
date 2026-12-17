"""Import every ORM model so ``Base.metadata`` is fully populated.

Alembic's ``env.py`` and the test suite both import this module so
``create_all``/autogenerate see the complete schema. When a new module adds
models, register them here.
"""

from app.modules.audit import models as _audit  # noqa: F401
from app.modules.auth import models as _auth  # noqa: F401
from app.modules.exceptions import models as _exceptions  # noqa: F401
from app.modules.imports import models as _imports  # noqa: F401
from app.modules.organizations import models as _organizations  # noqa: F401
from app.modules.periods import models as _periods  # noqa: F401
from app.modules.providers import models as _providers  # noqa: F401
from app.modules.reconciliation import models as _reconciliation  # noqa: F401
from app.modules.settlements import models as _settlements  # noqa: F401
from app.modules.transactions import models as _transactions  # noqa: F401
from app.modules.users import models as _users  # noqa: F401
from app.workers import models as _workers  # noqa: F401
