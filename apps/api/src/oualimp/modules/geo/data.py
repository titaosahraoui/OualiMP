"""Algeria's administrative division (2026 reform: 69 wilayas, 551 daïras, 1,541 communes).

Read once from `algeria.json`, built from the geoalgeria 2.4.0 dataset (names and codes under MIT),
which follows loi 26-06, JO n° 25 du 5 avril 2026. Commune codes are the official ones (e.g. 1601)."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from oualimp.errors import DomainError

DATA = Path(__file__).with_name("algeria.json")


class GeoError(DomainError):
    STATUS = {"commune_unknown": 422}


@dataclass(frozen=True)
class CommuneRef:
    code: int
    name: str
    name_ar: str


@dataclass(frozen=True)
class Daira:
    name: str
    communes: tuple[CommuneRef, ...]


@dataclass(frozen=True)
class Wilaya:
    code: int
    name: str
    name_ar: str
    dairas: tuple[Daira, ...]


@dataclass(frozen=True)
class Commune:
    """A commune with the daïra and wilaya it belongs to."""

    code: int
    name: str
    daira: str
    wilaya_code: int
    wilaya_name: str


@cache
def wilayas() -> tuple[Wilaya, ...]:
    """The 69 wilayas by code, each with its daïras and communes (sorted by name)."""
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    return tuple(
        Wilaya(
            code=w["code"],
            name=w["name"],
            name_ar=w["name_ar"],
            dairas=tuple(
                Daira(name=d["name"], communes=tuple(CommuneRef(**c) for c in d["communes"])) for d in w["dairas"]
            ),
        )
        for w in doc["wilayas"]
    )


@cache
def _communes() -> dict[int, Commune]:
    return {
        c.code: Commune(code=c.code, name=c.name, daira=d.name, wilaya_code=w.code, wilaya_name=w.name)
        for w in wilayas()
        for d in w.dairas
        for c in d.communes
    }


def get_commune(code: int) -> Commune:
    try:
        return _communes()[code]
    except KeyError:
        raise GeoError("commune_unknown") from None
