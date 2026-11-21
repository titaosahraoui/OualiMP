"""Withdrawals (loads, on a Delivery Note) and their Adjustments."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import adjustments as adjustment_service
from oualimp.modules.concrete import withdrawals as withdrawal_service
from oualimp.modules.concrete.api_common import DESK, MANAGERS, NOTE_VIEWERS, TAKERS, http_error
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Adjustment, Withdrawal
from oualimp.modules.concrete.schemas import (
    AdjustmentIn,
    AdjustmentOut,
    CancelIn,
    PaperWithdrawalIn,
    WithdrawalIn,
    WithdrawalOut,
)
from oualimp.modules.fleet import FleetError
from oualimp.modules.identity import CurrentUser

orders_router = APIRouter(prefix="/orders", tags=["concrete"])
router = APIRouter(prefix="/withdrawals", tags=["concrete"])


def withdrawal_out(w: Withdrawal) -> WithdrawalOut:
    return WithdrawalOut(
        id=w.id,
        number=w.number,
        order_id=w.order_id,
        order_number=w.order.number,
        quantity_m3=w.quantity_m3,
        truck=w.truck,
        driver=w.driver,
        vehicle_id=w.vehicle_id,
        driver_id=w.driver_id,
        status=w.status,
        created_by_name=w.created_by_name,
        created_at=w.created_at,
        exited_at=w.exited_at,
        exited_by_name=w.exited_by_name,
        cancelled_at=w.cancelled_at,
        cancel_reason=w.cancel_reason,
        paper=w.paper,
    )


def adjustment_out(a: Adjustment) -> AdjustmentOut:
    return AdjustmentOut(
        id=a.id,
        order_id=a.order_id,
        withdrawal_id=a.withdrawal_id,
        quantity_returned_m3=a.quantity_returned_m3,
        credit_amount=a.credit_amount,
        reason=a.reason,
        manager_id=a.manager_id,
        manager_name=a.manager_name,
        created_at=a.created_at,
    )


@orders_router.post("/{order_id}/withdrawals", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_withdrawal(
    order_id: uuid.UUID,
    body: WithdrawalIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.create_withdrawal(
            db,
            order_id,
            quantity_m3=body.quantity_m3,
            vehicle_id=body.vehicle_id,
            driver_id=body.driver_id,
            truck=body.truck,
            driver=body.driver,
            actor=me,
        )
    except (ConcreteError, FleetError) as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@orders_router.post("/{order_id}/paper-withdrawals", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_paper_withdrawal(
    order_id: uuid.UUID,
    body: PaperWithdrawalIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.create_paper_withdrawal(
            db,
            order_id,
            paper_number=body.paper_number,
            quantity_m3=body.quantity_m3,
            vehicle_id=body.vehicle_id,
            driver_id=body.driver_id,
            truck=body.truck,
            driver=body.driver,
            exited_at=body.exited_at,
            actor=me,
        )
    except (ConcreteError, FleetError) as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@orders_router.get("/{order_id}/withdrawals", responses={403: {}, 404: {}, 422: {}})
def list_withdrawals(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = NOTE_VIEWERS,
) -> list[WithdrawalOut]:
    try:
        items = withdrawal_service.list_withdrawals(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return [withdrawal_out(w) for w in items]


@router.post("/{id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_withdrawal(
    id: uuid.UUID,
    body: CancelIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.cancel_withdrawal(db, id, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@router.post("/{id}/adjustments", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_adjustment(
    id: uuid.UUID,
    body: AdjustmentIn,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> AdjustmentOut:
    try:
        adj = adjustment_service.create_adjustment(
            db,
            id,
            quantity_returned_m3=body.quantity_returned_m3,
            credit_amount=body.credit_amount,
            reason=body.reason,
            actor=me,
        )
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return adjustment_out(adj)


@orders_router.get("/{order_id}/adjustments", responses={403: {}, 404: {}, 422: {}})
def list_adjustments(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = DESK,
) -> list[AdjustmentOut]:
    try:
        items = adjustment_service.list_adjustments(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return [adjustment_out(a) for a in items]
