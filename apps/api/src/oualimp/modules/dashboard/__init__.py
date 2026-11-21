"""Dashboard: read-only aggregates for the Admin (fleet figures also for Managers). Public interface of the module."""

from oualimp.modules.dashboard.api import router
from oualimp.modules.dashboard.fleet import fleet_figures
from oualimp.modules.dashboard.schemas import DashboardOut, FleetFiguresOut
from oualimp.modules.dashboard.queries import DashboardError
from oualimp.modules.dashboard.service import dashboard_for

__all__ = ["DashboardError", "DashboardOut", "FleetFiguresOut", "dashboard_for", "fleet_figures", "router"]
