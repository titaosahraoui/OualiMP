"""Money invariants under random sequences of cash desk and Order actions (property-based, Hypothesis).

A state machine drives the real API: top-ups, Orders, payments, quantity increases, cancellations,
reductions, early closes, Overrides, Refund Decisions and Refunds. Any step may be refused (4xx); none may
fail (5xx). After every step two invariants must hold, read back through the API:

1. No Debt beyond what Overrides granted: the Customer's free money (balance, less what is paid toward
   charges not yet confirmed, less what is held) never goes below minus the remainders Overrides covered.
2. Each Order's ledger matches its total: what the ledger charged on the Order, less what is going back
   from it (credited, pending or queued as a cash Refund), equals its total_ttc once confirmed, 0 otherwise.

Each example runs in its own transaction, rolled back at the end, like the `db` fixture.
"""

from decimal import ROUND_DOWN, Decimal

from conftest import client_as
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule, run_state_machine_as_test
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from concrete.helpers import order_body, priced_plant
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.identity import Role
from oualimp.modules.notifications import install as install_notifications

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
DISCOUNTS = ["0.00", "3.33", "5.00", "12.50"]  # non-zero ones make rounded prices non-linear
GOING_BACK = {"reduction", "close_early"}  # sources of money going back that the ledger credits to the Order
RARELY = 3  # actions that end or shrink an Order act once in RARELY draws, so money has time to move


def money(value) -> Decimal:
    return Decimal(str(value))


def m3(hundredths: int) -> str:
    return f"{Decimal(hundredths) / 100:.2f}"


class MoneyMachine(RuleBasedStateMachine):
    engine: Engine  # set by the test below

    def __init__(self) -> None:
        super().__init__()
        self.conn = self.engine.connect()
        self.outer = self.conn.begin()
        factory = sessionmaker(bind=self.conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        install_notifications(factory)
        db = self.db = factory()
        self.plant, self.b25, self.adm = priced_plant(db)
        self.admin = client_as(db, Role.ADMIN)
        self.cashier = client_as(db, Role.CASHIER)
        self.agent = client_as(db, Role.COMMERCIAL_AGENT)
        self.manager = client_as(db, Role.MANAGER)
        self.customer = Customer(kind=CustomerKind.INDIVIDUAL, name="Client Test")
        db.add(self.customer)
        db.flush()
        self.orders: list[str] = []
        self.deposits: list[str] = []
        self.payments: list[str] = []
        self.debt_granted = ZERO  # remainders confirmed under an Override

    def teardown(self) -> None:
        self.db.close()
        self.outer.rollback()
        self.conn.close()

    # --- helpers -------------------------------------------------------------------------------

    @staticmethod
    def ok(r) -> bool:
        assert r.status_code < 500, r.text
        return r.status_code < 300

    def order(self, i: int) -> dict:
        return self.agent.get(f"/api/orders/{self.orders[i % len(self.orders)]}").json()

    def payable_path(self, o: dict) -> str | None:
        """Where the Order's current charge is paid: the Order itself, or its pending increase."""
        if o["status"] == "awaiting_payment":
            return f"/api/orders/{o['id']}"
        if o["pending_increase"] is not None:
            return f"/api/order-increases/{o['pending_increase']['id']}"
        return None

    # --- actions -------------------------------------------------------------------------------

    @rule(cents=st.integers(1_000, 5_000_000))
    def top_up(self, cents):
        amount = f"{Decimal(cents) / 100:.2f}"
        r = self.cashier.post(
            "/api/deposits", json={"customer_id": str(self.customer.id), "method": "cash", "amount": amount}
        )
        if self.ok(r):
            self.deposits.append(r.json()["id"])

    @rule(quantity=st.integers(1, 500), discount=st.sampled_from(DISCOUNTS))
    def take_order(self, quantity, discount):
        body = order_body(
            self.plant,
            self.b25,
            self.customer,
            admixture_id=str(self.adm.id),
            collected=True,
            km=0,
            quantity_m3=m3(quantity),
            discount_pct=discount,
        )
        r = self.admin.post("/api/orders", json=body)
        if self.ok(r):
            self.orders.append(r.json()["id"])

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99), method=st.sampled_from(["cash", "account_debit"]), quarters=st.integers(1, 4))
    def pay(self, i, method, quarters):
        path = self.payable_path(self.order(i))
        if path is None:
            return
        preview = self.cashier.get(f"{path}/payment").json()
        amount = money(preview["left_to_pay"]) * quarters / 4
        if method == "account_debit":
            amount = min(amount, money(preview["available_balance"]))
        amount = amount.quantize(CENT, rounding=ROUND_DOWN)
        if amount <= 0:
            return
        r = self.cashier.post(f"{path}/payments", json={"method": method, "amount": f"{amount:.2f}"})
        if self.ok(r):
            self.payments.append(r.json()["payment"]["id"])

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99), quantity=st.integers(1, 300))
    def request_increase(self, i, quantity):
        o = self.order(i)
        self.ok(self.agent.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": m3(quantity)}))

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99))
    def cancel_increase(self, i):
        inc = self.order(i)["pending_increase"]
        if inc is not None:
            self.ok(self.agent.post(f"/api/order-increases/{inc['id']}/cancel"))

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99))
    def cancel_order(self, i):
        if i % RARELY:
            return
        o = self.order(i)
        self.ok(self.agent.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Abandon du client"}))

    @precondition(lambda self: self.payments)
    @rule(i=st.integers(0, 99), by_admin=st.booleans())
    def cancel_payment(self, i, by_admin):
        payment_id = self.payments[i % len(self.payments)]
        c = self.admin if by_admin else self.cashier
        self.ok(c.post(f"/api/order-payments/{payment_id}/cancel", json={"reason": "Erreur de saisie"}))

    @precondition(lambda self: self.deposits)
    @rule(i=st.integers(0, 99), by_admin=st.booleans())
    def cancel_top_up(self, i, by_admin):
        deposit_id = self.deposits[i % len(self.deposits)]
        c = self.admin if by_admin else self.cashier
        self.ok(c.post(f"/api/deposits/{deposit_id}/cancel", json={"reason": "Erreur de saisie"}))

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99), hundredths=st.integers(1, 99))
    def reduce(self, i, hundredths):
        if i % RARELY:
            return
        o = self.order(i)
        new = (money(o["quantity_m3"]) * hundredths / 100).quantize(CENT, rounding=ROUND_DOWN)
        if new <= 0:
            return
        body = {"new_quantity_m3": f"{new:.2f}", "reason": "Chantier réduit"}
        self.ok(self.manager.post(f"/api/orders/{o['id']}/reduce", json=body))

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99))
    def close_early(self, i):
        if i % RARELY:
            return
        o = self.order(i)
        self.ok(self.manager.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier arrêté"}))

    @precondition(lambda self: self.orders)
    @rule(i=st.integers(0, 99))
    def confirm_under_override(self, i):
        o = self.order(i)
        if o["status"] != "awaiting_payment":
            return
        left = money(self.cashier.get(f"/api/orders/{o['id']}/payment").json()["left_to_pay"])
        self.ok(self.admin.post(f"/api/orders/{o['id']}/override", json={"reason": "Accord de la direction"}))
        if self.ok(self.cashier.post(f"/api/orders/{o['id']}/confirm-payment")):
            self.debt_granted += left

    @rule(i=st.integers(0, 99), cash=st.booleans())
    def decide_refund(self, i, cash):
        pending = self.admin.get("/api/refund-decisions").json()
        if pending:
            d = pending[i % len(pending)]
            self.ok(self.admin.post(f"/api/refund-decisions/{d['id']}/{'cash' if cash else 'credit'}"))

    @rule(i=st.integers(0, 99))
    def pay_refund(self, i):
        queued = self.cashier.get("/api/refunds", params={"pending": True}).json()
        if queued:
            self.ok(self.cashier.post(f"/api/refunds/{queued[i % len(queued)]['id']}/pay"))

    # --- invariants ----------------------------------------------------------------------------

    def entries(self) -> list[dict]:
        out: list[dict] = []
        params: dict = {"limit": 200}
        while True:
            page = self.cashier.get(f"/api/customers/{self.customer.id}/account", params=params).json()
            out += page["entries"]
            if page["next_cursor"] is None:
                return out
            params["cursor"] = page["next_cursor"]

    def going_back(self) -> list[dict]:
        """Money going back not yet on the ledger: pending Refund Decisions and queued cash Refunds."""
        decisions = self.admin.get("/api/refund-decisions").json()
        refunds = self.cashier.get("/api/refunds", params={"pending": True}).json()
        return [x for x in decisions + refunds if x["customer_id"] == str(self.customer.id)]

    @invariant()
    def money_adds_up(self):
        entries = self.entries()
        balance = money(entries[0]["balance_after"]) if entries else ZERO
        back = self.going_back()
        applied = {
            inc["id"]
            for inc in self.manager.get("/api/order-increases", params={"status": "confirmed", "limit": 200}).json()
        }
        committed = ZERO
        for order_id in self.orders:
            o = self.agent.get(f"/api/orders/{order_id}").json()

            # 2. The Order's ledger matches its total.
            on_order = [e for e in entries if e["ref_type"] == "order" and e["ref_id"] == order_id]
            charged = -sum((money(e["amount"]) for e in on_order if e["kind"] in ("order_charge", "reversal")), ZERO)
            credited = sum((money(e["amount"]) for e in on_order if e["kind"] == "order_credit"), ZERO)
            credited += sum(
                (money(x["amount"]) for x in back if x["order_id"] == order_id and x["source"] in GOING_BACK), ZERO
            )
            expected = money(o["total_ttc"]) if o["confirmed_at"] is not None else ZERO
            assert charged - credited == expected, (
                f"Order {o['number']} ({o['status']}, {o['quantity_m3']} m3): charged {charged} - "
                f"going back {credited} != {expected}"
            )

            # What is paid toward the Order's charges not yet confirmed (an applied increase counts toward it).
            awaiting = o["status"] == "awaiting_payment"
            pending_inc = o["pending_increase"]["id"] if o["pending_increase"] else None
            for p in self.cashier.get(f"/api/orders/{order_id}/payments").json():
                if p["cancelled_at"] is not None:
                    continue
                toward_order = p["increase_id"] is None or p["increase_id"] in applied
                if (awaiting and toward_order) or (pending_inc is not None and p["increase_id"] == pending_inc):
                    committed += money(p["amount"])

        # 1. No Debt beyond what Overrides granted.
        held = sum((money(x["amount"]) for x in back if x["source"] == "cancellation"), ZERO)
        free = balance - committed - held
        assert free >= -self.debt_granted, (
            f"free money {free} (balance {balance}, committed {committed}, held {held}) "
            f"below the Debt Overrides granted ({self.debt_granted})"
        )


def test_money_invariants_hold_under_random_cash_desk_activity(engine):
    MoneyMachine.engine = engine
    run_state_machine_as_test(
        MoneyMachine,
        settings=settings(
            max_examples=50,
            stateful_step_count=40,
            deadline=None,
            suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
        ),
    )
