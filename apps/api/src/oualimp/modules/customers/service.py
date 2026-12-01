"""Customers. Raises CustomerError with stable codes; the API layer maps them to HTTP."""

import re
import uuid
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.errors import DomainError
from oualimp.modules.audit import changes, record_event
from oualimp.modules.customers.models import Customer, CustomerKind
from oualimp.modules.customers.schemas import CustomerIn, CustomerPatch, WalkInIn
from oualimp.modules.identity import CurrentUser, Role
from oualimp.pagination import paginate

PHONE_STRIP = re.compile(r"[\s.\-]")
PHONE_OK = re.compile(r"\+?\d{9,15}")
NIF_OK = re.compile(r"\d{15,20}")


class CustomerError(DomainError):
    STATUS = {
        "customer_not_found": 404,
        "nif_taken": 409,
        "forbidden_role": 403,
        "walk_in_phone_is_customer": 409,
    }


Occasional = Literal["exclude", "include", "only"]


def _audit(db: Session, actor: CurrentUser, action: str, customer: Customer, data: dict[str, Any]) -> None:
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action=action,
        entity_type="customer",
        entity_id=customer.id,
        data=data,
    )


def _normalise_phone(raw: str | None) -> str | None:
    if raw is None:
        return None
    phone = PHONE_STRIP.sub("", raw)
    if not (phone.isascii() and PHONE_OK.fullmatch(phone)):
        raise CustomerError("phone_invalid")
    return phone


def _normalise_nif(raw: str | None) -> str | None:
    if raw is None:
        return None
    nif = re.sub(r"\s", "", raw)
    if not (nif.isascii() and NIF_OK.fullmatch(nif)):
        raise CustomerError("nif_invalid")
    return nif


def _check_kind_rule(kind: CustomerKind, name: str | None, company_name: str | None) -> None:
    if kind is CustomerKind.INDIVIDUAL and name is None:
        raise CustomerError("name_required")
    if kind is CustomerKind.BUSINESS and company_name is None:
        raise CustomerError("company_name_required")


def _snapshot(c: Customer) -> dict[str, Any]:
    return {
        "kind": c.kind.value,
        "name": c.name,
        "company_name": c.company_name,
        "phone": c.phone,
        "nif": c.nif,
        "rc": c.rc,
        "active": c.active,
    }


def get_customer(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise CustomerError("customer_not_found")
    return customer


# Unique per Customer (the id breaks ties on the name), so paging never skips or repeats one.
CUSTOMER_KEYS = (Customer.sort_name, Customer.id)


def search_customers(
    db: Session,
    q: str,
    *,
    include_inactive: bool,
    limit: int,
    occasional: Occasional = "exclude",
    cursor: str | None = None,
) -> tuple[list[Customer], str | None]:
    """A page of Customers matching `q` case-insensitively on name, company name, phone, NIF or legacy
    number, ordered by display name, and the cursor for the next page, if any. Walk-in Customers are
    left out unless `occasional` asks for them."""
    stmt = select(Customer)
    if occasional == "exclude":
        stmt = stmt.where(Customer.occasional.is_(False))
    elif occasional == "only":
        stmt = stmt.where(Customer.occasional.is_(True))
    if not include_inactive:
        stmt = stmt.where(Customer.active.is_(True))
    q = q.strip()
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        columns = (Customer.name, Customer.company_name, Customer.phone, Customer.nif, Customer.legacy_number)
        stmt = stmt.where(or_(*(col.ilike(pattern, escape="\\") for col in columns)))
    return paginate(db.scalars, stmt, CUSTOMER_KEYS, cursor=cursor, limit=limit, descending=False)


def _nif_free(db: Session, nif: str | None, own_id: uuid.UUID | None) -> None:
    if nif is None:
        return
    stmt = select(Customer.id).where(Customer.nif == nif)
    if own_id is not None:
        stmt = stmt.where(Customer.id != own_id)
    if db.scalar(stmt) is not None:
        raise CustomerError("nif_taken")


def _flush_unique_nif(db: Session, customer: Customer) -> None:
    """A concurrent insert of the same NIF lands here; the savepoint keeps the session usable."""
    try:
        with db.begin_nested():
            db.add(customer)
            db.flush()
    except IntegrityError:
        raise CustomerError("nif_taken") from None


def create_customer(db: Session, data: CustomerIn, actor: CurrentUser) -> Customer:
    customer = insert_customer(db, data)
    _audit(db, actor, "customer.created", customer, created_event(customer))
    return customer


def created_event(customer: Customer) -> dict[str, Any]:
    return {"display_name": customer.display_name, "kind": customer.kind.value}


def insert_customer(db: Session, data: CustomerIn) -> Customer:
    """Validate and insert a Customer, without auditing it (`create_customer` audits; the import's dry
    run must not, so that it never takes the audit-chain lock)."""
    _check_kind_rule(data.kind, data.name, data.company_name)
    phone = _normalise_phone(data.phone)
    nif = _normalise_nif(data.nif)
    _nif_free(db, nif, None)
    customer = Customer(
        kind=data.kind,
        name=data.name,
        company_name=data.company_name,
        phone=phone,
        nif=nif,
        rc=data.rc,
        active=True,
    )
    _flush_unique_nif(db, customer)
    db.refresh(customer)
    return customer


def find_or_create_walk_in(db: Session, data: WalkInIn, actor: CurrentUser) -> Customer:
    """The Walk-in Customer for `data`: the latest active occasional Customer with the same phone (its stored
    name is kept), else a new one. A phone held by a regular Customer is refused, so the
    agent picks that Customer instead. No phone, no match: a new record each time."""
    _check_kind_rule(data.kind, data.name, data.company_name)
    phone = _normalise_phone(data.phone)
    if phone is not None:
        same_phone = select(Customer).where(Customer.phone == phone, Customer.active.is_(True))
        if db.scalar(same_phone.where(Customer.occasional.is_(False)).limit(1)) is not None:
            raise CustomerError("walk_in_phone_is_customer")
        stmt = same_phone.where(Customer.occasional.is_(True)).order_by(Customer.created_at.desc(), Customer.id)
        if (known := db.scalar(stmt.limit(1))) is not None:
            return known
    customer = Customer(
        kind=data.kind,
        name=data.name,
        company_name=data.company_name,
        phone=phone,
        active=True,
        occasional=True,
    )
    db.add(customer)
    db.flush()
    db.refresh(customer)
    _audit(db, actor, "customer.created", customer, created_event(customer) | {"occasional": True})
    return customer


def update_customer(db: Session, customer_id: uuid.UUID, data: CustomerPatch, actor: CurrentUser) -> Customer:
    customer = get_customer(db, customer_id)
    given = data.model_fields_set
    if data.active is not None and actor.role not in (Role.MANAGER, Role.ADMIN):
        raise CustomerError("forbidden_role")
    before = _snapshot(customer)

    kind = data.kind if data.kind is not None else customer.kind
    name = data.name if "name" in given else customer.name
    company_name = data.company_name if "company_name" in given else customer.company_name
    _check_kind_rule(kind, name, company_name)
    phone = _normalise_phone(data.phone) if "phone" in given else customer.phone
    nif = _normalise_nif(data.nif) if "nif" in given else customer.nif
    if nif != customer.nif:
        _nif_free(db, nif, customer.id)

    customer.kind, customer.name, customer.company_name = kind, name, company_name
    customer.phone, customer.nif = phone, nif
    if "rc" in given:
        customer.rc = data.rc
    if data.active is not None:
        customer.active = data.active
    promoted = data.occasional is False and customer.occasional
    if promoted:
        customer.occasional = False
    _flush_unique_nif(db, customer)
    if promoted:
        _audit(db, actor, "customer.promoted", customer, {"display_name": customer.display_name})
    if diff := changes(before, _snapshot(customer)):
        _audit(db, actor, "customer.updated", customer, {"display_name": customer.display_name, "changes": diff})
    return customer
