"""The printable Delivery Note of a Withdrawal."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import withdrawals as withdrawal_service
from oualimp.modules.concrete.api_common import NOTE_VIEWERS, http_error
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Withdrawal
from oualimp.modules.concrete.schemas import (
    DeliveryNoteAdmixtureOut,
    DeliveryNoteCustomerOut,
    DeliveryNoteOut,
    DeliveryNotePlantOut,
    DeliveryNoteProductOut,
)
from oualimp.modules.identity import CurrentUser

router = APIRouter(prefix="/withdrawals", tags=["concrete"])


def delivery_note_out(w: Withdrawal, company_name: str) -> DeliveryNoteOut:
    o = w.order
    customer = None
    if o.customer is not None:
        customer = DeliveryNoteCustomerOut(
            display_name=o.customer.display_name,
            phone=o.customer.phone,
        )
    admixture = None
    if o.admixture is not None:
        admixture = DeliveryNoteAdmixtureOut(
            name=o.admixture.name,
            dosage=o.admixture.dosage,
        )
    return DeliveryNoteOut(
        company_name=company_name,
        number=w.number,
        status=w.status,
        created_at=w.created_at,
        exited_at=w.exited_at,
        plant=DeliveryNotePlantOut(code=o.plant.code, name=o.plant.name),
        order_number=o.number,
        customer=customer,
        internal_recipient=o.internal_recipient,
        destination=o.destination,
        product=DeliveryNoteProductOut(code=o.product.code, name=o.product.name),
        admixture=admixture,
        quantity_m3=w.quantity_m3,
        truck=w.truck,
        driver=w.driver,
        collected=o.collected,
        with_pump=o.with_pump,
        created_by_name=w.created_by_name,
    )


@router.get("/{id}/note", responses={403: {}, 404: {}, 422: {}})
def get_delivery_note(
    id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    me: CurrentUser = NOTE_VIEWERS,
) -> DeliveryNoteOut:
    try:
        w = withdrawal_service.get_withdrawal(db, id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return delivery_note_out(w, request.app.state.settings.company_name)
