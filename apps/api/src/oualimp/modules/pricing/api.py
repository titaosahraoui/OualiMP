import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.modules.pricing import catalogue
from oualimp.modules.pricing.catalogue import PricingError
from oualimp.modules.pricing.schemas import (
    AdmixtureIn,
    AdmixtureOut,
    AdmixturePatch,
    ProductIn,
    ProductOut,
    ProductPatch,
)

router = APIRouter(tags=["pricing"])

STATUS = {
    "product_not_found": 404,
    "admixture_not_found": 404,
    "product_code_taken": 409,
    "admixture_name_taken": 409,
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
