"""Imports every module's models so `Base.metadata` is complete (used by Alembic)."""

import oualimp.modules.accounts  # noqa: F401
import oualimp.modules.audit  # noqa: F401
import oualimp.modules.cashdesk  # noqa: F401
import oualimp.modules.concrete  # noqa: F401
import oualimp.modules.customers  # noqa: F401
import oualimp.modules.fleet  # noqa: F401
import oualimp.modules.identity  # noqa: F401
import oualimp.modules.notifications  # noqa: F401
import oualimp.modules.numbering  # noqa: F401
import oualimp.modules.pricing  # noqa: F401
