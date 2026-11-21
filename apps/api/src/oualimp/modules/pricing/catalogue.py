"""Products and Admixtures. Raises PricingError with stable codes; the API layer maps them to HTTP."""

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.errors import DomainError
from oualimp.modules.audit import changes, record_event
from oualimp.modules.identity import CurrentUser
from oualimp.modules.pricing.models import Admixture, Product
from oualimp.modules.pricing.schemas import AdmixtureIn, AdmixturePatch, ProductIn, ProductPatch

PRODUCT_CODE = re.compile(r"[A-Z0-9-]{1,10}")


class PricingError(DomainError):
    STATUS = {
        "product_not_found": 404,
        "admixture_not_found": 404,
        "product_code_taken": 409,
        "admixture_name_taken": 409,
    }


def _audit(
    db: Session, actor: CurrentUser, action: str, entity_type: str, entity_id: uuid.UUID, data: dict[str, Any]
) -> None:
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )


def normalize_product_code(raw: str) -> str:
    """Validate before upper-casing (Unicode case mapping can change the text, e.g. ß -> SS)."""
    code = raw.strip()
    if not code.isascii() or not PRODUCT_CODE.fullmatch(code.upper()):
        raise PricingError("product_code_invalid")
    return code.upper()


def _flush_unique(db: Session, row: Product | Admixture, taken: str) -> None:
    """A concurrent insert of the same key lands here; the savepoint keeps the session usable."""
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        raise PricingError(taken) from None


# --- products -------------------------------------------------------------------------------


def get_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise PricingError("product_not_found")
    return product


def list_products(db: Session, *, include_inactive: bool) -> list[Product]:
    stmt = select(Product)
    if not include_inactive:
        stmt = stmt.where(Product.active.is_(True))
    return list(db.scalars(stmt.order_by(Product.code)))


def _product_snapshot(p: Product) -> dict[str, Any]:
    return {"name": p.name, "active": p.active}


def create_product(db: Session, data: ProductIn, actor: CurrentUser) -> Product:
    code = normalize_product_code(data.code)
    if db.scalar(select(Product.id).where(Product.code == code)) is not None:
        raise PricingError("product_code_taken")
    product = Product(code=code, name=data.name, active=True)
    _flush_unique(db, product, "product_code_taken")
    db.refresh(product)
    _audit(db, actor, "product.created", "product", product.id, {"code": product.code, "name": product.name})
    return product


def update_product(db: Session, product_id: uuid.UUID, data: ProductPatch, actor: CurrentUser) -> Product:
    product = get_product(db, product_id)
    before = _product_snapshot(product)
    if data.name is not None:
        product.name = data.name
    if data.active is not None:
        product.active = data.active
    db.flush()
    if diff := changes(before, _product_snapshot(product)):
        _audit(db, actor, "product.updated", "product", product.id, {"code": product.code, "changes": diff})
    return product


# --- admixtures -----------------------------------------------------------------------------


def get_admixture(db: Session, admixture_id: uuid.UUID) -> Admixture:
    admixture = db.get(Admixture, admixture_id)
    if admixture is None:
        raise PricingError("admixture_not_found")
    return admixture


def list_admixtures(db: Session, *, include_inactive: bool) -> list[Admixture]:
    stmt = select(Admixture)
    if not include_inactive:
        stmt = stmt.where(Admixture.active.is_(True))
    return list(db.scalars(stmt.order_by(Admixture.name)))


def _admixture_snapshot(a: Admixture) -> dict[str, Any]:
    return {"name": a.name, "dosage": a.dosage, "active": a.active}


def create_admixture(db: Session, data: AdmixtureIn, actor: CurrentUser) -> Admixture:
    if db.scalar(select(Admixture.id).where(Admixture.name == data.name)) is not None:
        raise PricingError("admixture_name_taken")
    admixture = Admixture(name=data.name, dosage=data.dosage, active=True)
    _flush_unique(db, admixture, "admixture_name_taken")
    db.refresh(admixture)
    _audit(
        db, actor, "admixture.created", "admixture", admixture.id, {"name": admixture.name, "dosage": admixture.dosage}
    )
    return admixture


def update_admixture(db: Session, admixture_id: uuid.UUID, data: AdmixturePatch, actor: CurrentUser) -> Admixture:
    admixture = get_admixture(db, admixture_id)
    before = _admixture_snapshot(admixture)
    if data.name is not None and data.name != admixture.name:
        taken = db.scalar(select(Admixture.id).where(Admixture.name == data.name, Admixture.id != admixture.id))
        if taken is not None:
            raise PricingError("admixture_name_taken")
        admixture.name = data.name
    if "dosage" in data.model_fields_set:
        admixture.dosage = data.dosage
    if data.active is not None:
        admixture.active = data.active
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise PricingError("admixture_name_taken") from None
    if diff := changes(before, _admixture_snapshot(admixture)):
        _audit(db, actor, "admixture.updated", "admixture", admixture.id, {"name": admixture.name, "changes": diff})
    return admixture
