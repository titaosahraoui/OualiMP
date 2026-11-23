"""Fleet: Lessors, Vehicles, Drivers (and Out of Service). Public interface of the module."""

from oualimp.modules.fleet.api import router
from oualimp.modules.fleet.models import Driver, Lessor, Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.fleet.picking import pick_driver, pick_pump, pick_truck
from oualimp.modules.fleet.service import FleetError, list_vehicles

__all__ = [
    "Driver",
    "FleetError",
    "Lessor",
    "Ownership",
    "Vehicle",
    "VehicleKind",
    "pick_driver",
    "pick_pump",
    "list_vehicles",
    "pick_truck",
    "plate_key",
    "router",
]
