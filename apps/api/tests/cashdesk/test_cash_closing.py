from conftest import client_as
from helpers import cancel, deposit

from oualimp.config import get_settings
from oualimp.modules.identity import Role


def close(c, **body):
    return c.post("/api/cash-closings", json={"counted_cash": "0.00"} | body)


def test_expected_counts_only_live_cash_of_this_cashier_today(db, customer, freezer, monkeypatch):
    monkeypatch.setattr(get_settings(), "session_idle_minutes", 10_000)  # the clock jumps within this test
    freezer.move_to("2026-11-18T08:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    cashier2_client = client_as(db, Role.CASHIER, "cashier2")
    deposit(cashier_client, customer, amount="1000.00")
    deposit(cashier_client, customer, method="card", reference="A1", amount="500.00")
    cancelled = deposit(cashier_client, customer, amount="300.00").json()
    cancel(cashier_client, cancelled, "erreur")
    deposit(cashier2_client, customer, amount="700.00")
    freezer.move_to("2026-11-17T22:30:00Z")  # 23:30 Algiers, previous day
    deposit(cashier_client, customer, amount="50.00")
    freezer.move_to("2026-11-18T18:00:00Z")
    p = cashier_client.get("/api/cash-closings/preview").json()
    assert (p["day"], p["expected_cash"], p["cash_top_up_count"], p["closed"]) == ("2026-11-18", "1000.00", 1, None)
    # The previous Algiers day is previewable too.
    q = cashier_client.get("/api/cash-closings/preview", params={"day": "2026-11-17"}).json()
    assert (q["expected_cash"], q["cash_top_up_count"]) == ("50.00", 1)


def test_close_with_difference_needs_note(cashier_client, customer):
    deposit(cashier_client, customer, amount="1000.00")
    r = close(cashier_client, counted_cash="990.00")
    assert (r.status_code, r.json()) == (422, {"detail": "note_required"})
    r = close(cashier_client, counted_cash="990.00", note="   ")  # blank counts as no note
    assert r.json() == {"detail": "note_required"}
    c = close(cashier_client, counted_cash="990.00", note="Billet manquant")
    assert c.status_code == 201
    c = c.json()
    assert (c["expected_cash"], c["counted_cash"], c["difference"]) == ("1000.00", "990.00", "-10.00")
    assert (c["note"], c["cashier_name"]) == ("Billet manquant", "Cashier")


def test_exact_count_needs_no_note_and_blank_note_is_none(cashier_client, customer):
    deposit(cashier_client, customer, amount="1000.00")
    c = close(cashier_client, counted_cash="1000.00", note="  ").json()
    assert (c["difference"], c["note"]) == ("0.00", None)


def test_surplus_is_a_positive_difference(cashier_client, customer):
    deposit(cashier_client, customer, amount="1000.00")
    c = close(cashier_client, counted_cash="1010.50", note="Excédent").json()
    assert c["difference"] == "10.50"


def test_closed_desk_refuses_deposits_and_second_closing(cashier_client, customer):
    assert close(cashier_client).status_code == 201
    r = deposit(cashier_client, customer)
    assert (r.status_code, r.json()) == (409, {"detail": "cash_desk_closed"})
    r = close(cashier_client)
    assert (r.status_code, r.json()) == (409, {"detail": "already_closed"})
    p = cashier_client.get("/api/cash-closings/preview").json()
    assert p["closed"]["difference"] == "0.00"


def test_refused_deposit_on_closed_desk_takes_no_number(cashier_client, cashier2_client, customer):
    close(cashier_client)
    deposit(cashier_client, customer)
    assert deposit(cashier2_client, customer).json()["number"].endswith("000001")


def test_closing_one_cashier_does_not_close_another(cashier_client, cashier2_client, customer):
    close(cashier_client)
    assert deposit(cashier2_client, customer).status_code == 201
    assert close(cashier2_client, counted_cash="15000.00").status_code == 201


def test_forgotten_day_can_be_closed_later_but_not_future(db, freezer):
    freezer.move_to("2026-11-19T09:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    assert close(cashier_client, day="2026-11-18").status_code == 201
    r = close(cashier_client, day="2026-11-20")
    assert (r.status_code, r.json()) == (422, {"detail": "day_in_future"})
    r = cashier_client.get("/api/cash-closings/preview", params={"day": "2026-11-20"})
    assert (r.status_code, r.json()) == (422, {"detail": "day_in_future"})
    # Closing yesterday leaves today open.
    assert close(cashier_client).status_code == 201


def test_day_is_the_algiers_day(db, freezer):
    freezer.move_to("2026-11-18T23:30:00Z")  # already the 19th in Algiers
    cashier_client = client_as(db, Role.CASHIER)
    assert close(cashier_client).json()["day"] == "2026-11-19"


def test_cashier_cannot_cancel_after_closing_manager_can_and_snapshot_stays(cashier_client, manager_client, customer):
    d = deposit(cashier_client, customer, amount="1000.00").json()
    closing = close(cashier_client, counted_cash="1000.00").json()
    r = cancel(cashier_client, d, "erreur")
    assert (r.status_code, r.json()) == (403, {"detail": "cancel_not_allowed"})
    assert cancel(manager_client, d, "erreur").status_code == 200
    stored = manager_client.get("/api/cash-closings").json()
    assert [(x["id"], x["expected_cash"], x["difference"]) for x in stored] == [(closing["id"], "1000.00", "0.00")]


def test_closing_is_audited_and_visible_to_manager(cashier_client, manager_client, admin_client, customer, freezer):
    deposit(cashier_client, customer, amount="1000.00")
    c = close(cashier_client, counted_cash="990.00", note="Billet manquant").json()
    rows = manager_client.get("/api/cash-closings", params={"day": c["day"]}).json()
    assert [r["id"] for r in rows] == [c["id"]]
    ev = admin_client.get("/api/admin/audit").json()["items"][0]
    assert (ev["action"], ev["entity_type"], ev["entity_id"], ev["actor_name"]) == (
        "cash_closing.created",
        "cash_closing",
        c["id"],
        "cashier",
    )
    assert ev["data"] == {"day": c["day"], "expected_cash": "1000.00", "counted_cash": "990.00", "difference": "-10.00"}


def test_listing_scope_and_order(cashier_client, cashier2_client, manager_client, admin_client, customer, db):
    # "Zed" sorts after "Cashier": create the later name first to prove ordering is by name.
    zed = client_as(db, Role.CASHIER, "zed")
    close(zed)
    close(cashier2_client)
    close(cashier_client)
    mine = cashier_client.get("/api/cash-closings").json()
    assert [r["cashier_name"] for r in mine] == ["Cashier"]
    everyone = manager_client.get("/api/cash-closings").json()
    assert [r["cashier_name"] for r in everyone] == ["Cashier", "Cashier2", "Zed"]
    assert len(admin_client.get("/api/cash-closings").json()) == 3
    assert manager_client.get("/api/cash-closings", params={"day": "2020-01-01"}).json() == []


def test_roles(agent_client, guard_client, manager_client, customer):
    for c in (agent_client, guard_client, manager_client):
        assert close(c).json() == {"detail": "forbidden_role"}
        assert c.get("/api/cash-closings/preview").json() == {"detail": "forbidden_role"}
    assert agent_client.get("/api/cash-closings").json() == {"detail": "forbidden_role"}
    assert guard_client.get("/api/cash-closings").json() == {"detail": "forbidden_role"}


def test_amount_validation(cashier_client):
    for bad in ("-1.00", "1.234", "abc", "1000000000000.00"):
        assert close(cashier_client, counted_cash=bad).json() == {"detail": "invalid_request"}


def test_expected_cash_is_top_ups_plus_order_payments_minus_refunds_cheques_apart(
    agent_client, cashier_client, cashier2_client, admin_client, db, customer, freezer
):
    from concrete.helpers import make_order

    freezer.move_to("2026-11-18T09:00:00Z")
    deposit(cashier_client, customer, amount="5000.00")
    deposit(cashier_client, customer, method="cheque", reference="CH-1", bank="BNA", amount="400.00")
    deposit(cashier2_client, customer, amount="999.00")  # another Cashier
    o = make_order(agent_client, db, customer)  # 23324.00
    pay = f"/api/orders/{o['id']}/payments"
    assert cashier_client.post(pay, json={"method": "cash", "amount": "3000.00"}).status_code == 201
    cheque = {"method": "cheque", "amount": "600.00", "reference": "CH-2", "bank": "CPA"}
    assert cashier_client.post(pay, json=cheque).status_code == 201
    assert cashier_client.post(pay, json={"method": "account_debit", "amount": "500.00"}).status_code == 201
    # The Order is cancelled: its 4100.00 is held; the Admin orders a cash Refund the Cashier pays out.
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulé"}).status_code == 200
    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/cash").status_code == 200
    (ref,) = cashier_client.get("/api/refunds", params={"pending": "true"}).json()
    assert cashier_client.post(f"/api/refunds/{ref['id']}/pay").status_code == 200

    p = cashier_client.get("/api/cash-closings/preview").json()
    assert (p["cash_top_ups"], p["cash_top_up_count"]) == ("5000.00", 1)
    assert (p["cash_order_payments"], p["cash_order_payment_count"]) == ("3000.00", 1)
    assert (p["cash_refunds"], p["cash_refund_count"]) == ("4100.00", 1)
    assert (p["cheque_total"], p["cheque_count"]) == ("1000.00", 2)
    assert (p["expected_cash"], p["cash_top_up_count"]) == ("3900.00", 1)  # 5000 + 3000 - 4100

    c = close(cashier_client, counted_cash="3900.00").json()
    assert (c["expected_cash"], c["cash_top_ups"], c["cash_order_payments"], c["cash_refunds"]) == (
        "3900.00",
        "5000.00",
        "3000.00",
        "4100.00",
    )
    assert (c["cheque_total"], c["cheque_count"], c["difference"]) == ("1000.00", 2, "0.00")
    (listed,) = cashier_client.get("/api/cash-closings").json()
    assert (listed["cash_refunds"], listed["cheque_count"]) == ("4100.00", 2)
