"""Dated, immutable Price Lists per Plant, and the lookup of the prices in force."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.identity import CurrentUser
from oualimp.modules.pricing.catalogue import PricingError, get_admixture, get_product
from oualimp.modules.pricing.models import PriceItem, PriceKind, PriceList
from oualimp.modules.pricing.quote import Prices
from oualimp.money import to_str


def current_list(db: Session, plant_id: uuid.UUID, on: date) -> PriceList | None:
    stmt = (
        select(PriceList)
        .where(PriceList.plant_id == plant_id, PriceList.valid_from <= on)
        .order_by(PriceList.valid_from.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def list_price_lists(db: Session, plant_id: uuid.UUID) -> list[PriceList]:
    stmt = select(PriceList).where(PriceList.plant_id == plant_id).order_by(PriceList.valid_from.desc())
    return list(db.scalars(stmt))


def items_of(db: Session, price_list_id: uuid.UUID) -> list[PriceItem]:
    return list(db.scalars(select(PriceItem).where(PriceItem.price_list_id == price_list_id)))


def current_prices(
    db: Session,
    plant_id: uuid.UUID,
    product_id: uuid.UUID,
    admixture_id: uuid.UUID | None,
    *,
    on: date,
) -> Prices:
    """Prices of the list in force on the Algiers day `on`; PricingError says why they can't be quoted."""
    price_list = current_list(db, plant_id, on)
    if price_list is None:
        raise PricingError("no_price_list")
    if not get_product(db, product_id).active:
        raise PricingError("product_inactive")
    if admixture_id is not None and not get_admixture(db, admixture_id).active:
        raise PricingError("admixture_inactive")
    amounts = {(i.kind, i.ref_id): i.amount for i in items_of(db, price_list.id)}
    product = amounts.get((PriceKind.PRODUCT_M3, product_id))
    if product is None:
        raise PricingError("product_not_priced")
    admixture = None
    if admixture_id is not None:
        admixture = amounts.get((PriceKind.ADMIXTURE_M3, admixture_id))
        if admixture is None:
            raise PricingError("admixture_not_priced")
    return Prices(
        price_list_id=price_list.id,
        product_m3=product,
        admixture_m3=admixture,
        transport_km=amounts[(PriceKind.TRANSPORT_KM, None)],
        pump_m3=amounts[(PriceKind.PUMP_M3, None)],
        pump_km=amounts[(PriceKind.PUMP_KM, None)],
    )


def create_price_list(
    db: Session,
    plant_id: uuid.UUID,
    *,
    valid_from: date,
    transport_km: Decimal,
    pump_m3: Decimal,
    pump_km: Decimal,
    products: dict[uuid.UUID, Decimal],
    admixtures: dict[uuid.UUID, Decimal],
    actor: CurrentUser,
) -> PriceList:
    """Validates everything before the first insert: a refused list writes nothing."""
    if not products:
        raise PricingError("products_required")
    if valid_from < algiers_day(now_utc()):
        raise PricingError("valid_from_in_past")
    product_codes = {pid: get_product(db, pid).code for pid in products}
    admixture_names = {aid: get_admixture(db, aid).name for aid in admixtures}
    if db.scalar(select(PriceList.id).where(PriceList.plant_id == plant_id, PriceList.valid_from == valid_from)):
        raise PricingError("price_list_exists")

    price_list = PriceList(
        plant_id=plant_id,
        valid_from=valid_from,
        created_by=actor.id,
        created_by_name=actor.full_name,
    )
    try:
        with db.begin_nested():  # a concurrent create of the same day lands on the unique key
            db.add(price_list)
            db.flush()
    except IntegrityError:
        raise PricingError("price_list_exists") from None
    rows = [
        (PriceKind.TRANSPORT_KM, None, transport_km),
        (PriceKind.PUMP_M3, None, pump_m3),
        (PriceKind.PUMP_KM, None, pump_km),
        *((PriceKind.PRODUCT_M3, pid, amount) for pid, amount in products.items()),
        *((PriceKind.ADMIXTURE_M3, aid, amount) for aid, amount in admixtures.items()),
    ]
    db.add_all(PriceItem(price_list_id=price_list.id, kind=k, ref_id=r, amount=a) for k, r, a in rows)
    db.flush()
    db.refresh(price_list)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="price_list.created",
        entity_type="price_list",
        entity_id=price_list.id,
        data={
            "plant_id": str(plant_id),
            "valid_from": valid_from.isoformat(),
            "transport_km": to_str(transport_km),
            "pump_m3": to_str(pump_m3),
            "pump_km": to_str(pump_km),
            "products": {product_codes[pid]: to_str(a) for pid, a in products.items()},
            "admixtures": {admixture_names[aid]: to_str(a) for aid, a in admixtures.items()},
        },
    )
    return price_list
