import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete.api_common import TAKERS
from oualimp.modules.concrete.suggestions import suggest_delivery
from oualimp.modules.fleet import Ownership, Vehicle
from oualimp.modules.identity import CurrentUser
from oualimp.money import Quantity

router = APIRouter(prefix="/delivery-suggestion")


class SuggestedTruckOut(BaseModel):
    id: uuid.UUID
    label: str
    plate: str
    capacity_m3: Quantity | None
    rented: bool


class SuggestedPumpOut(BaseModel):
    id: uuid.UUID
    label: str
    plate: str
    rented: bool


class DeliverySuggestionOut(BaseModel):
    trucks: list[SuggestedTruckOut]
    busy_trucks: int
    load_m3: Quantity | None
    rotations: int | None
    pumps: list[SuggestedPumpOut]
    busy_pumps: int


def _truck(v: Vehicle) -> SuggestedTruckOut:
    return SuggestedTruckOut(
        id=v.id, label=v.label, plate=v.plate, capacity_m3=v.capacity_m3, rented=v.ownership is Ownership.RENTED
    )


def _pump(v: Vehicle) -> SuggestedPumpOut:
    return SuggestedPumpOut(id=v.id, label=v.label, plate=v.plate, rented=v.ownership is Ownership.RENTED)


@router.get("", responses={403: {}, 404: {}, 422: {}})
def delivery_suggestion(
    plant_id: uuid.UUID,
    quantity_m3: Quantity = Query(),
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> DeliverySuggestionOut:
    """Free trucks (with rotations for `quantity_m3`) and free Pumps of the Plant, for the order form."""
    s = suggest_delivery(db, plant_id, quantity_m3, me)
    return DeliverySuggestionOut(
        trucks=[_truck(t) for t in s.trucks],
        busy_trucks=s.busy_trucks,
        load_m3=s.load_m3,
        rotations=s.rotations,
        pumps=[_pump(p) for p in s.pumps],
        busy_pumps=s.busy_pumps,
    )
