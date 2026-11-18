import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.db import get_db
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access, get_plant, require_roles
from oualimp.modules.pricing import catalogue, price_lists
from oualimp.modules.pricing.catalogue import PricingError
from oualimp.modules.pricing.models import Admixture, PriceKind, PriceList, Product
from oualimp.modules.pricing.schemas import (
    AdmixtureIn,
    AdmixtureOut,
    AdmixturePatch,
    AdmixturePriceOut,
    PriceListIn,
    PriceListOut,
    ProductIn,
    ProductOut,
    ProductPatch,
    ProductPriceOut,
)

router = APIRouter(tags=["pricing"])

STATUS = {
    "product_not_found": 404,
    "admixture_not_found": 404,
    "product_code_taken": 409,
    "admixture_name_taken": 409,
    "price_list_exists": 409,
}

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
ADMIN = Depends(require_roles())  # Admin always passes


def http_error(e: PricingError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


@router.get("/products")
def list_products(
    include_inactive: bool = False, db: Session = Depends(get_db), _: CurrentUser = DESK
) -> list[ProductOut]:
    return [ProductOut.model_validate(p) for p in catalogue.list_products(db, include_inactive=include_inactive)]


@router.post("/products", status_code=201, responses={409: {}, 422: {}})
def create_product(body: ProductIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> ProductOut:
    try:
        product = catalogue.create_product(db, body, me)
    except PricingError as e:
        raise http_error(e) from None
    db.commit()
    return ProductOut.model_validate(product)


@router.patch("/products/{product_id}", responses={404: {}, 422: {}})
def update_product(
    product_id: uuid.UUID, body: ProductPatch, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> ProductOut:
    try:
        product = catalogue.update_product(db, product_id, body, me)
    except PricingError as e:
        raise http_error(e) from None
    db.commit()
    return ProductOut.model_validate(product)


@router.get("/admixtures")
def list_admixtures(
    include_inactive: bool = False, db: Session = Depends(get_db), _: CurrentUser = DESK
) -> list[AdmixtureOut]:
    return [AdmixtureOut.model_validate(a) for a in catalogue.list_admixtures(db, include_inactive=include_inactive)]


@router.post("/admixtures", status_code=201, responses={409: {}, 422: {}})
def create_admixture(body: AdmixtureIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> AdmixtureOut:
    try:
        admixture = catalogue.create_admixture(db, body, me)
    except PricingError as e:
        raise http_error(e) from None
    db.commit()
    return AdmixtureOut.model_validate(admixture)


@router.patch("/admixtures/{admixture_id}", responses={404: {}, 409: {}, 422: {}})
def update_admixture(
    admixture_id: uuid.UUID, body: AdmixturePatch, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> AdmixtureOut:
    try:
        admixture = catalogue.update_admixture(db, admixture_id, body, me)
    except PricingError as e:
        raise http_error(e) from None
    db.commit()
    return AdmixtureOut.model_validate(admixture)


# --- price lists ----------------------------------------------------------------------------


def price_list_out(db: Session, price_list: PriceList, *, active_only: bool) -> PriceListOut:
    items = price_lists.items_of(db, price_list.id)
    single = {i.kind: i.amount for i in items if i.ref_id is None}
    products = []
    for item in (i for i in items if i.kind == PriceKind.PRODUCT_M3):
        p = db.get(Product, item.ref_id)
        if p is not None and (p.active or not active_only):
            products.append(ProductPriceOut(product_id=p.id, code=p.code, name=p.name, amount=item.amount))
    admixtures = []
    for item in (i for i in items if i.kind == PriceKind.ADMIXTURE_M3):
        a = db.get(Admixture, item.ref_id)
        if a is not None and (a.active or not active_only):
            admixtures.append(AdmixturePriceOut(admixture_id=a.id, name=a.name, dosage=a.dosage, amount=item.amount))
    return PriceListOut(
        id=price_list.id,
        plant_id=price_list.plant_id,
        valid_from=price_list.valid_from,
        transport_km=single[PriceKind.TRANSPORT_KM],
        pump_m3=single[PriceKind.PUMP_M3],
        pump_km=single[PriceKind.PUMP_KM],
        products=sorted(products, key=lambda x: x.code),
        admixtures=sorted(admixtures, key=lambda x: x.name),
        created_by_name=price_list.created_by_name,
        created_at=price_list.created_at,
    )


@router.get("/plants/{plant_id}/price-lists", responses={404: {}})
def list_price_lists(plant_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = ADMIN) -> list[PriceListOut]:
    get_plant(db, plant_id)
    return [price_list_out(db, pl, active_only=False) for pl in price_lists.list_price_lists(db, plant_id)]


@router.post("/plants/{plant_id}/price-lists", status_code=201, responses={404: {}, 409: {}, 422: {}})
def create_price_list(
    plant_id: uuid.UUID, body: PriceListIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> PriceListOut:
    get_plant(db, plant_id)
    products = {p.product_id: p.amount for p in body.products}
    admixtures = {a.admixture_id: a.amount for a in body.admixtures}
    try:
        if len(products) != len(body.products) or len(admixtures) != len(body.admixtures):
            raise PricingError("duplicate_price")
        price_list = price_lists.create_price_list(
            db,
            plant_id,
            valid_from=body.valid_from,
            transport_km=body.transport_km,
            pump_m3=body.pump_m3,
            pump_km=body.pump_km,
            products=products,
            admixtures=admixtures,
            actor=me,
        )
    except PricingError as e:
        raise http_error(e) from None
    out = price_list_out(db, price_list, active_only=False)
    db.commit()
    return out


@router.get("/plants/{plant_id}/price-list/current", responses={403: {}, 404: {}})
def current_price_list(plant_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> PriceListOut:
    get_plant(db, plant_id)
    ensure_plant_access(me, plant_id)
    price_list = price_lists.current_list(db, plant_id, algiers_day(now_utc()))
    if price_list is None:
        raise HTTPException(404, "no_price_list")
    return price_list_out(db, price_list, active_only=True)
