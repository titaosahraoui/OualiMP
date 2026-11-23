"""Algeria's wilayas, daïras and communes. Public interface of the module."""

from oualimp.modules.geo.api import router
from oualimp.modules.geo.data import Commune, GeoError, Wilaya, get_commune, wilayas

__all__ = ["Commune", "GeoError", "Wilaya", "get_commune", "router", "wilayas"]
