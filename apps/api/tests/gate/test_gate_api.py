from concrete.helpers import confirmed_order, client_for_plant, priced_plant
from oualimp.modules.identity import Role


def make_withdrawal(agent_client, cashier_client, db, customer, **kw) -> dict:
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"} | kw,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_scan_marks_exited_once(guard_client, agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    w = make_withdrawal(agent_client, cashier_client, db, customer)
    r = guard_client.post("/api/gate/exits", json={"number": f" {w['number'].lower()} "})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "exited"
    assert data["exited_at"] is not None
    assert data["number"] == w["number"]
    assert data["order_number"] == w["order_number"]
    assert data["customer_name"] == customer.display_name
    assert data["product_code"] == "B25"
    assert data["truck"] == "12345-120-16"
    assert data["driver"] == "Karim"

    # Second scan returns 409 already_exited
    again = guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert (again.status_code, again.json()) == (409, {"detail": "already_exited"})

    # Lookup returns details
    lookup = guard_client.get(f"/api/gate/withdrawals/{w['number']}")
    assert lookup.status_code == 200
    assert lookup.json()["exited_at"] == data["exited_at"]


def test_cancelled_unknown_and_other_plant(guard_client, agent_client, cashier_client, db, customer):
    w = make_withdrawal(agent_client, cashier_client, db, customer)
    agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Annulé"})

    # Cancelled note scan
    r_canc = guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert (r_canc.status_code, r_canc.json()) == (409, {"detail": "withdrawal_cancelled"})

    # Unknown note scan
    r_unknown = guard_client.post("/api/gate/exits", json={"number": "BL-P1-2026-999999"})
    assert (r_unknown.status_code, r_unknown.json()) == (404, {"detail": "withdrawal_not_found"})

    # P2 guard tries to scan P1 note
    p2, _, _ = priced_plant(db, "P2")
    guard_p2 = client_for_plant(db, p2, "guard_p2", Role.GATE_GUARD)
    w2 = make_withdrawal(agent_client, cashier_client, db, customer)
    r_p2 = guard_p2.post("/api/gate/exits", json={"number": w2["number"]})
    assert (r_p2.status_code, r_p2.json()) == (403, {"detail": "plant_forbidden"})


def test_todays_exits_list(guard_client, agent_client, cashier_client, db, customer, freezer):
    # 23:30 UTC on 2026-11-18 is 00:30 on 2026-11-19 in Algiers (UTC+1)
    freezer.move_to("2026-11-18T23:30:00Z")
    w = make_withdrawal(agent_client, cashier_client, db, customer)
    r_exit = guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert r_exit.status_code == 200

    # Querying without day defaults to today in Algiers (2026-11-19)
    today_list = guard_client.get("/api/gate/exits").json()["items"]
    assert len(today_list) == 1
    assert today_list[0]["number"] == w["number"]

    # Querying 2026-11-18 has 0 exits
    yesterday_list = guard_client.get("/api/gate/exits?day=2026-11-18").json()["items"]
    assert len(yesterday_list) == 0


def test_only_gate_guard_scans(agent_client, cashier_client, admin_client, db, customer):
    w = make_withdrawal(agent_client, cashier_client, db, customer)
    # Agent cannot scan
    assert agent_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 403
    # Cashier cannot scan
    assert cashier_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 403
    # Admin can scan
    assert admin_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200


def all_pages(client, url: str) -> list[list[str]]:
    """Follow `next_cursor` from `url` to the end; the Delivery Note numbers of each page."""
    pages, cursor = [], None
    while True:
        sep = "&" if "?" in url else "?"
        r = client.get(url + (f"{sep}cursor={cursor}" if cursor else ""))
        assert r.status_code == 200, r.text
        pages.append([x["number"] for x in r.json()["items"]])
        cursor = r.json()["next_cursor"]
        if cursor is None:
            return pages


def test_exits_page_through_every_note_once(
    guard_client, agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    notes = []
    for i in range(5):
        # Two pairs leave in the same instant: the Delivery Note number breaks the tie.
        if i in (1, 3):
            freezer.tick(60)
        notes.append(make_withdrawal(agent_client, cashier_client, db, customer)["number"])
        assert guard_client.post("/api/gate/exits", json={"number": notes[-1]}).status_code == 200
    # Another Plant's exit and yesterday's stay out of every page.
    p2, _, _ = priced_plant(db, "P2")
    guard_p2 = client_for_plant(db, p2, "guard_p2", Role.GATE_GUARD)
    assert all_pages(guard_p2, "/api/gate/exits") == [[]]
    newest_first = notes[::-1]
    assert all_pages(guard_client, "/api/gate/exits?limit=2") == [
        newest_first[0:2],
        newest_first[2:4],
        newest_first[4:],
    ]
    assert all_pages(guard_client, "/api/gate/exits?day=2026-11-17&limit=2") == [[]]
    assert all_pages(admin_client, "/api/gate/exits?day=2026-11-18&limit=3") == [newest_first[0:3], newest_first[3:]]


def test_exits_limit_bounds_and_bad_cursor(guard_client):
    assert guard_client.get("/api/gate/exits?limit=200").status_code == 200
    assert guard_client.get("/api/gate/exits?limit=201").status_code == 422
    r = guard_client.get("/api/gate/exits?cursor=not-a-cursor")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_cursor"})


def test_exits_summary_counts_the_whole_day(guard_client, agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    for qty in ("1.00", "1.50", "0.25"):
        w = make_withdrawal(agent_client, cashier_client, db, customer, quantity_m3=qty)
        guard_client.post("/api/gate/exits", json={"number": w["number"]})
    # Created but not out yet: not counted.
    make_withdrawal(agent_client, cashier_client, db, customer)
    assert guard_client.get("/api/gate/exits?limit=1").json()["next_cursor"] is not None
    assert guard_client.get("/api/gate/exits/summary").json() == {"count": 3, "volume_m3": "2.75"}
    assert guard_client.get("/api/gate/exits/summary?day=2026-11-17").json() == {"count": 0, "volume_m3": "0.00"}
    p2, _, _ = priced_plant(db, "P2")
    guard_p2 = client_for_plant(db, p2, "guard_p2", Role.GATE_GUARD)
    assert guard_p2.get("/api/gate/exits/summary").json() == {"count": 0, "volume_m3": "0.00"}
