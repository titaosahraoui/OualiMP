import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.changes import PendingReturn, run_return_hooks
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import (
    Adjustment,
    OrderKind,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.concrete.orders import get_order, lock_order, value_of
from oualimp.modules.concrete.withdrawals import refresh_status, withdrawn_m3
from oualimp.modules.identity import CurrentUser, ensure_plant_access
from oualimp.money import to_str


def create_adjustment(
    db: Session,
    withdrawal_id: uuid.UUID,
    *,
    quantity_returned_m3: Decimal,
    credit_amount: Decimal,
    reason: str,
    actor: CurrentUser,
) -> Adjustment:
    if quantity_returned_m3 == Decimal("0.00") and credit_amount == Decimal("0.00"):
        raise ConcreteError("adjustment_empty")
    withdrawal = db.get(Withdrawal, withdrawal_id)
    if withdrawal is None:
        raise ConcreteError("withdrawal_not_found")
    ensure_plant_access(actor, withdrawal.plant_id)
    order = lock_order(db, withdrawal.order_id, actor)
    withdrawal = (
        db.execute(
            select(Withdrawal)
            .where(Withdrawal.id == withdrawal_id)
            .with_for_update(of=Withdrawal)
            .execution_options(populate_existing=True)
        )
        .scalar_one()
    )
    if withdrawal.status != WithdrawalStatus.EXITED:
        raise ConcreteError("withdrawal_not_exited")

    stmt = select(func.coalesce(func.sum(Adjustment.quantity_returned_m3), Decimal("0.00"))).where(
        Adjustment.withdrawal_id == withdrawal.id
    )
    already_returned = db.scalar(stmt) or Decimal("0.00")
    max_returnable = withdrawal.quantity_m3 - already_returned
    if quantity_returned_m3 > max_returnable:
        raise ConcreteError("quantity_returned_too_large")

    if credit_amount > Decimal("0.00") and order.kind != OrderKind.SALE:
        raise ConcreteError("not_sale")
    if order.kind == OrderKind.SALE:
        # Returned concrete goes back to the Order (re-delivered, or credited by a reduction or an
        # early close), so credits may only cover concrete the Customer keeps: all the Order's
        # Adjustment credits together never exceed the value of what stays delivered.
        credited = db.scalar(
            select(func.coalesce(func.sum(Adjustment.credit_amount), Decimal("0.00"))).where(
                Adjustment.order_id == order.id
            )
        ) or Decimal("0.00")
        delivered_after = withdrawn_m3(db, order) - quantity_returned_m3
        if credited + credit_amount > value_of(order, delivered_after):
            raise ConcreteError("credit_too_large")

    adj = Adjustment(
        id=uuid.uuid4(),
        order_id=order.id,
        withdrawal_id=withdrawal.id,
        quantity_returned_m3=quantity_returned_m3,
        credit_amount=credit_amount,
        reason=reason,
        manager_id=actor.id,
        manager_name=actor.full_name,
        created_at=now_utc(),
    )
    db.add(adj)
    db.flush()

    if credit_amount > Decimal("0.00") and order.customer_id is not None:
        run_return_hooks(
            db,
            PendingReturn(
                order=order,
                amount=credit_amount,
                source="adjustment",
                reason=reason,
                ref_type="adjustment",
                ref_id=adj.id,
                label=withdrawal.number,
            ),
            actor,
        )

    refresh_status(db, order)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="adjustment.created",
        entity_type="adjustment",
        entity_id=adj.id,
        data={
            "order_number": order.number,
            "withdrawal_number": withdrawal.number,
            "quantity_returned_m3": to_str(quantity_returned_m3),
            "credit_amount": to_str(credit_amount),
            "reason": reason,
        },
    )
    return adj


def list_adjustments(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> list[Adjustment]:
    order = get_order(db, order_id, actor)
    stmt = select(Adjustment).where(Adjustment.order_id == order.id).order_by(Adjustment.created_at.asc(), Adjustment.id.asc())
    return list(db.scalars(stmt))
