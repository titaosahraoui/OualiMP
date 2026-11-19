"""Dashboard: read-only aggregates for the Admin. Public interface of the module."""

from oualimp.modules.dashboard.api import router
from oualimp.modules.dashboard.schemas import DashboardOut
from oualimp.modules.dashboard.service import DashboardError, dashboard_for

__all__ = ["DashboardError", "DashboardOut", "dashboard_for", "router"]
