import uuid
from datetime import UTC, datetime

from concrete.helpers import client_for_plant, confirmed_order, last_event, make_order, priced_plant
from oualimp.modules.concrete import Order
from oualimp.modules.identity import Role

NOW = "2026-11-18T10:00:00Z"  # before the real clock: later times expire the test sessions
LATER = "2026-11-18T10:20:00Z"  # paper notes are entered after the Order's confirmation (within the session idle time)


def paper_order(agent_client, cashier_client, db, customer, freezer) -> dict:
    """A 2.00 m³ Order at P1 confirmed at NOW; the clock then moves to LATER."""
    freezer.move_to(NOW)
    o = confirmed_order(agent_client, cashier_client, db, customer)
    freezer.move_to(LATER)
    return o


def body(**kw) -> dict:
    return {
        "paper_number": "BLP-P1-000123",
        "quantity_m3": "1.00",
        "truck": "T1",
        "driver": "D1",
        "exited_at": "2026-11-18T11:15:00+01:00",
    } | kw


def post(client, order_id: str, **kw):
    return client.post(f"/api/orders/{order_id}/paper-withdrawals", json=body(**kw))


def test_paper_withdrawal_is_exited_and_counts(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    r = post(agent_client, o["id"], paper_number=" blp-p1-000123 ", quantity_m3="2.00", truck="t1")
    assert r.status_code == 201, r.text
    w = r.json()
    assert (w["number"], w["status"], w["paper"], w["truck"]) == ("BLP-P1-000123", "exited", True, "T1")
    assert datetime.fromisoformat(w["exited_at"]) == datetime(2026, 11, 18, 10, 15, tzinfo=UTC)
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["withdrawn_m3"]) == ("completed", "2.00")
    ev = last_event(db)
    assert ev.action == "withdrawal.paper_entered"
    assert ev.data == {
        "number": "BLP-P1-000123",
        "order_number": o["number"],
        "quantity_m3": "2.00",
        "exited_at": "2026-11-18T10:15:00+00:00",
    }


def test_system_withdrawals_are_not_paper(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"}
    ).json()
    assert w["paper"] is False


def test_paper_number_rules(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    assert post(agent_client, o["id"], quantity_m3="0.50").status_code == 201
    r = post(agent_client, o["id"], quantity_m3="0.50")
    assert (r.status_code, r.json()) == (409, {"detail": "paper_number_taken"})
    for bad in ("BLP-P2-000001", "BLP-P1-123", "BL-P1-2026-000001", "BLP-P1-0000001"):
        r = post(agent_client, o["id"], paper_number=bad, quantity_m3="0.50")
        assert (r.status_code, r.json()) == (422, {"detail": "paper_number_invalid"}), bad


def test_paper_exit_time_window(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    r = post(agent_client, o["id"], exited_at="2026-11-18T10:21:00Z")
    assert (r.status_code, r.json()) == (422, {"detail": "exited_at_in_future"})
    r = post(agent_client, o["id"], exited_at="2026-11-18T11:15:00", paper_number="BLP-P1-000124")
    assert r.status_code == 422  # a time without its offset is ambiguous
    # An Order confirmed long ago: the 30-day limit applies.
    db.get(Order, uuid.UUID(o["id"])).confirmed_at = datetime(2026, 9, 1, tzinfo=UTC)
    db.flush()
    r = post(agent_client, o["id"], exited_at="2026-10-19T10:19:00Z")
    assert (r.status_code, r.json()) == (422, {"detail": "exited_at_too_old"})
    r = post(agent_client, o["id"], exited_at="2026-10-19T10:20:00Z", quantity_m3="0.50")
    assert r.status_code == 201, r.text


def test_paper_exit_not_before_the_order_was_confirmed(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)  # confirmed at 10:00Z
    r = post(agent_client, o["id"], exited_at="2026-11-18T10:59:00+01:00")  # 09:59Z
    assert (r.status_code, r.json()) == (422, {"detail": "exited_at_before_order"})
    r = post(agent_client, o["id"], exited_at="2026-11-18T11:00:00+01:00")  # 10:00Z, the confirmation itself
    assert r.status_code == 201, r.text


def test_paper_respects_remaining_and_status(agent_client, cashier_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    r = post(agent_client, o["id"], quantity_m3="2.01")
    assert (r.status_code, r.json()) == (409, {"detail": "quantity_exceeds_remaining"})
    awaiting = make_order(agent_client, db, customer)
    r = post(agent_client, awaiting["id"], paper_number="BLP-P1-000200")
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_withdrawable"})


def test_paper_withdrawal_rules_downstream(
    agent_client, cashier_client, guard_client, manager_client, db, customer, freezer
):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    w = post(manager_client, o["id"]).json()
    r = agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Erreur"})
    assert (r.status_code, r.json()) == (409, {"detail": "already_exited"})
    r = guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert (r.status_code, r.json()) == (409, {"detail": "already_exited"})
    r = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments", json={"quantity_returned_m3": "0.50", "reason": "Retour"}
    )
    assert r.status_code == 201, r.text


def test_paper_roles(agent_client, cashier_client, guard_client, db, customer, freezer):
    o = paper_order(agent_client, cashier_client, db, customer, freezer)
    assert post(cashier_client, o["id"]).status_code == 403
    assert post(guard_client, o["id"]).status_code == 403
    p2, _, _ = priced_plant(db, "P2")
    agent_p2 = client_for_plant(db, p2, "agent_p2", Role.COMMERCIAL_AGENT)
    r = post(agent_p2, o["id"])
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
