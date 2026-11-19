# Plan 4 — Withdrawals & Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Commercial Agent records Withdrawals (truck loads) from a confirmed Order and prints a barcoded A5 Delivery Note; the Gate Guard scans it at the exit, which marks it delivered; quantity increases get their own Payment Confirmation, reductions and early closes credit the unwithdrawn value, and a Manager corrects problems after exit with an Adjustment.

**Architecture:** Withdrawals, quantity changes and Adjustments live in `concrete` (overview §4); a new `gate` module owns the exit scan and reaches Withdrawals only through `oualimp.modules.concrete`. `cashdesk` extends Payment Confirmation to quantity increases, reusing the Plan 3 credit check and Overrides. Every money movement goes through `accounts.post_entry`. The web app gets a Withdrawals section and Delivery Note print on the Order page, a gate scan screen, and Manager/Cashier actions for quantity changes.

**Tech Stack:** unchanged from Plan 3. New web dependency: `jsbarcode@3.11.6` (Code128 SVG for the Delivery Note).

**Spec:** `docs/architecture/overview.md` (§4 `concrete`/`gate`, §5 withdrawal/adjustment, §6 Money "Quantity increase … Reduction / early close" + Concrete flow, §6 Documents, §8 row 4) + `GLOSSARY.md` (Withdrawal, Delivery Note, Gate Exit, Adjustment, Order status, Withdrawal status) + `docs/adr/0002-customer-account-ledger.md`.

## Global Constraints

Plans 1–3 Global Constraints still apply (`/api` prefix, `{"detail": "<code>"}` errors, French only in `fr.json`, UUIDv4 keys, `timestamptz` UTC, money as 2-decimal strings via `oualimp.money`, module imports only via `oualimp.modules.<name>`, every new table granted to `oualimp_app`, services never commit, pricing formulas and `round_cents` half-up). In addition:

- Delivery Note numbers: `BL-<PLANT>-YYYY-NNNNNN` via `next_number("BL", at=…, plant_code=plant.code)`, gapless, taken only after validation; a cancelled Withdrawal keeps its number, marked cancelled.
- Withdrawal status values (exact): `created`, `exited`, `cancelled`. A Withdrawal never touches money.
- Withdrawn quantity of an Order = Σ quantity of its non-cancelled Withdrawals − Σ `quantity_returned_m3` of its Adjustments; remaining = `quantity_m3 − withdrawn`. A Withdrawal may not exceed remaining (409 `quantity_exceeds_remaining`).
- Order status after any Withdrawal/Adjustment/quantity change (never touches `awaiting_confirmation` or `closed_early`): withdrawn ≥ `quantity_m3` → `completed`; withdrawn > 0 → `in_progress`; else `open`.
- Money for quantity changes is always the difference of two `quote()` results on the Order's **stored** prices and discount: `delta = quote(new_qty).total_ttc − quote(old_qty).total_ttc`. Increase → `order_charge` of `−delta` (Payment Confirmation rules: allowed if `balance − delta ≥ −credit_limit`, else only with an Override); reduction/early close → `order_credit` of `+delta` (DB check `kind <> 'order_credit' or amount > 0`). Labels: Order number; Adjustment credit label: Delivery Note number.
- Early close with nothing withdrawn credits the full `total_ttc` (no pump ever travelled); with something withdrawn the Order is reduced to the withdrawn quantity (pump travel stays charged).
- Lock order (extends Plan 3's): cashier → order row → withdrawal row → Customer account → number counter → audit. The gate exit locks only the withdrawal row.
- Audit actions added: `withdrawal.cancelled`, `order.quantity_reduced`, `order.closed_early`, `adjustment.created`, `override.voided`.
- Role access (Admin always passes `require_roles`; Plant access on every route):

  | Capability | commercial_agent | cashier | manager | gate_guard |
  |---|---|---|---|---|
  | Create Withdrawal, print Delivery Note, cancel a `created` one | ✓ | — | ✓ | — |
  | View Withdrawals / Delivery Note | ✓ | ✓ | ✓ | ✓ |
  | Gate exit scan, today's exits | — | — | — | ✓ |
  | Request quantity increase, cancel a pending one | ✓ | — | ✓ | — |
  | Confirm a sale increase (payment) | — | ✓ | — | — |
  | Approve an internal increase, reduce quantity, close early, Adjustment | — | — | ✓ | — |

## Decisions this plan makes (not fixed by the spec — review before executing)

1. **One Delivery Note page per print, reprints allowed.** The A5 page shows the barcode, Order and truck details and two signature boxes (*Le chauffeur*, *Le client*); the Agent prints as many copies as needed. No print counter.
2. **Cancelling a Withdrawal** before its Gate Exit is allowed to the Agent (own Plant) and the Manager, with a reason, audited. After exit it is refused (409 `already_exited`); problems after exit go through an Adjustment.
3. **Quantity increase is a request** (`order_increase`, status `pending → confirmed | cancelled`): the Agent/Manager asks, the Cashier confirms it like a Payment Confirmation (sale) or the Manager approves it (Internal Order). One pending request per Order. An Override may be granted while an increase is pending; the next confirmation (initial or increase) consumes it, as in Plan 3.
4. **Reduction and early close are Manager actions** (they give money back). Reduction keeps the Order going at a smaller quantity (≥ withdrawn, > 0); early close needs no `created` (unexited) Withdrawal (409 `withdrawals_pending`). An unused Override is voided when its Order is cancelled or closed early (audited `override.voided`) — Plan 3 follow-up.
5. **Adjustments** apply to one exited Withdrawal: `quantity_returned_m3` (0 … that Withdrawal's quantity, returns quantity to the Order's remaining, no money) and/or `credit_amount` (> 0, sale Orders only, posts an `adjustment` entry, ≤ the Order's `total_ttc`); at least one of the two; reason mandatory. Adjustments never charge more — more concrete is a quantity increase.
6. **Gate scan input** is the Delivery Note number typed by a USB scanner (keyboard wedge, ends with Enter) or by hand; trimmed and upper-cased. A second scan returns 409 `already_exited`; the screen then looks the Withdrawal up to show "Déjà sortie à HH:mm".
7. **Paper fallback during outages is not in this plan.** Entering pre-printed paper Delivery Notes afterwards needs its own numbering series and an "exited on paper" path; it goes into Plan 5 (ops runbook) with the outage procedure.
8. **Agent discount hint** (Plan 3 gap): `GET /api/auth/me/ceiling` returns the caller's own role ceiling; the Order form shows "Remise max : N %".

## Review Focus

1. **Over-withdrawal.** Withdrawals adding up to exactly the remaining quantity succeed and complete the Order; one more 0.01 m³ is 409 `quantity_exceeds_remaining` and takes no BL number (the next one has no gap). Two Agents racing for the last m³ cannot both succeed (order row lock). (Task 1)
2. **Gate scan edge cases.** Second scan → 409 `already_exited` (time still readable); cancelled BL → 409 `withdrawal_cancelled`; unknown number → 404; a BL of another Plant → 403 `plant_forbidden`; lower-case or padded input still matches. (Task 2)
3. **Credit on early close.** 2 m³ delivered with Pump (km 10, total 29 274.00), 0.50 m³ withdrawn → credit 21 063.00 (pump travel kept); same Order with nothing withdrawn → credit 29 274.00. Ledger net for the Order equals the final `total_ttc` (or 0 when nothing was withdrawn). (Task 4)
4. **Increase money stays consistent.** 2 → 3 m³ (collected, with Admixture) charges exactly 11 662.00 = 34 986.00 − 23 324.00; Credit Limit boundary and Override behave as in Plan 3; the Order's `total_ttc` equals the sum of its charges. (Task 3)
5. **State after reversals.** Cancelling a `created` Withdrawal of a `completed` Order puts it back to `in_progress`; an Adjustment returning quantity does the same; cancelling after exit is refused. (Tasks 1, 4)

---

## File Structure

```
apps/api/
  alembic/versions/0015_withdrawals.py, 0016_order_changes.py
  src/oualimp/
    main.py, all_models.py
    modules/identity/   api_auth.py (+ /me/ceiling), schemas.py
    modules/concrete/   withdrawals.py, changes.py, adjustments.py (new); models.py, orders.py, schemas.py, api.py, __init__.py
    modules/gate/       __init__.py, service.py, schemas.py, api.py (new)
    modules/cashdesk/   confirmations.py (+ increases), schemas.py, api.py
    modules/accounts/   models.py (order_credit check)
  tests/
    concrete/test_withdrawals_api.py, test_quantity_changes.py, test_adjustments.py
    gate/test_gate_api.py
    cashdesk/test_increase_confirmation.py
apps/web/src/
  orders/ WithdrawalsCard.tsx, WithdrawalForm.tsx, QuantityActions.tsx, AdjustmentModal.tsx (+ tests); OrderPage.tsx, OrderForm.tsx, queries.ts
  withdrawals/ DeliveryNotePage.tsx, deliveryNote.css, Barcode.tsx (+ tests)
  gate/ GatePage.tsx (+ test)
  cash/ ConfirmationsPage.tsx, PaymentPanel.tsx
  layout/nav.ts, App.tsx, i18n/fr.json, test/server.ts
infrastructure/docker/walk-plan4.sh
docs/architecture/overview.md, GLOSSARY.md (unchanged unless a term moves), README.md
```

---

### Task 1: Withdrawals — create, list, cancel; Delivery Note data

**Files:**
- Create: `modules/concrete/withdrawals.py`, `alembic/versions/0015_withdrawals.py`, `tests/concrete/test_withdrawals_api.py`
- Modify: `modules/concrete/{models.py, orders.py, schemas.py, api.py, __init__.py}`, `all_models.py`

**Interfaces:**
- Consumes: `lock_order`, `get_order`, Order fields (concrete); `next_number` (numbering); `get_plant`, `ensure_plant_access` (identity); `record_event`; `now_utc`; `Quantity`, `to_str`; `Settings.company_name` (via `request.app.state.settings`, as cashdesk receipts do).
- Produces:
  - `class WithdrawalStatus(StrEnum)`: `created, exited, cancelled`.
  - Table `withdrawal(id, number varchar(28) unique, order_id fk concrete_order, plant_id uuid, quantity_m3 numeric(8,2) check > 0, truck varchar(20), driver varchar(80), status, created_by, created_by_name varchar(120), created_at, exited_at null, exited_by null, exited_by_name null, cancelled_at null, cancelled_by null, cancel_reason varchar(500) null)`; indexes `(order_id)`, `(plant_id, exited_at)`. `plant_id` is a copy of the Order's, so the gate can filter without joining.
  - `withdrawn_m3(db, order) -> Decimal` (Global Constraints formula; Adjustments' returned quantity is added in Task 4 — until then the term is 0) and `refresh_status(db, order) -> None` (Global Constraints rule), both exported.
  - `create_withdrawal(db, order_id, *, quantity_m3, truck, driver, actor) -> Withdrawal` — `lock_order`; status `open | in_progress` (else 409 `order_not_withdrawable`); `quantity_m3 ≤ remaining` (409 `quantity_exceeds_remaining`); **then** `next_number("BL", …)`; insert; `refresh_status`.
  - `cancel_withdrawal(db, withdrawal_id, *, reason, actor) -> Withdrawal` — `lock_order` (via the Withdrawal's order) → lock withdrawal row; `exited` → 409 `already_exited`; `cancelled` → 409 `already_cancelled`; set `cancelled_*`; `refresh_status`; audit `withdrawal.cancelled` `{"number", "order_number", "quantity_m3", "reason"}`.
  - `get_withdrawal(db, withdrawal_id, actor)` (404 `withdrawal_not_found`, then plant access), `list_withdrawals(db, order_id, actor) -> list[Withdrawal]` (oldest first), `find_by_number(db, number) -> Withdrawal | None` and `lock_withdrawal_by_number(db, number) -> Withdrawal | None` (for `gate`), `mark_exited(db, w, actor) -> None`.
  - `OrderOut` gains `withdrawn_m3`, `remaining_m3`.
  - Routes: `POST /api/orders/{order_id}/withdrawals` (`COMMERCIAL_AGENT, MANAGER`) body `{quantity_m3: Quantity, truck: 2–20 SAFE_TEXT upper-cased, driver: 2–80 SAFE_TEXT}` → 201 `WithdrawalOut{id, number, order_id, order_number, quantity_m3, truck, driver, status, created_by_name, created_at, exited_at, exited_by_name, cancelled_at, cancel_reason}`; `GET /api/orders/{order_id}/withdrawals`; `POST /api/withdrawals/{id}/cancel` `{reason 3–500}` (`COMMERCIAL_AGENT, MANAGER`); `GET /api/withdrawals/{id}/note` (`COMMERCIAL_AGENT, CASHIER, MANAGER, GATE_GUARD`) → `DeliveryNoteOut{company_name, number, status, created_at, exited_at, plant: {code, name}, order_number, customer: {display_name, phone} | null, internal_recipient, destination, product: {code, name}, admixture: {name, dosage} | null, quantity_m3, truck, driver, collected, with_pump, created_by_name}`.

- [ ] **Step 1: Write the failing tests** (use `make_order` + a confirmed Order: add `confirmed_order(client_agent, cashier_client, db, customer, **kw)` to `tests/concrete/helpers.py`, which deposits enough and confirms payment)

```python
def test_withdrawals_up_to_remaining_complete_the_order(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-20T08:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)          # 2.00 m³
    url = f"/api/orders/{o['id']}/withdrawals"
    w1 = agent_client.post(url, json={"quantity_m3": "1.50", "truck": "12345-120-16", "driver": "Karim"}).json()
    assert (w1["number"], w1["status"]) == ("BL-P1-2026-000001", "created")
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "in_progress"
    r = agent_client.post(url, json={"quantity_m3": "0.51", "truck": "X1", "driver": "Ali"})
    assert (r.status_code, r.json()) == (409, {"detail": "quantity_exceeds_remaining"})
    w2 = agent_client.post(url, json={"quantity_m3": "0.50", "truck": "X1", "driver": "Ali"}).json()
    assert w2["number"] == "BL-P1-2026-000002"                                 # refusal left no gap
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["withdrawn_m3"], o2["remaining_m3"]) == ("completed", "2.00", "0.00")

def test_unconfirmed_order_cannot_be_withdrawn(agent_client, db, customer): ...   # 409 order_not_withdrawable

def test_cancel_created_returns_quantity_and_audits(agent_client, cashier_client, admin_client, db, customer): ...
    # withdraw all 2.00 → completed; cancel w (reason "Camion en panne") → status cancelled, order in_progress, remaining 2.00
    # audit withdrawal.cancelled; cancel again → 409 already_cancelled

def test_cancel_after_exit_refused(...): ...   # mark_exited via service → 409 already_exited

def test_other_plant_forbidden(db, ...): ...   # P2 agent: POST/GET/cancel → 403 plant_forbidden

def test_delivery_note(agent_client, ...): ...
    # note has company_name "OualiMP", order_number CMD-…, product code B25, truck upper-cased "12345-120-16", customer display_name

def test_cashier_cannot_withdraw(cashier_client, ...): ...   # 403 forbidden_role
```

- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/concrete/test_withdrawals_api.py -v` → FAIL
- [ ] **Step 3: Implement** model, migration, `withdrawals.py`, schemas, routes, `OrderOut` fields.
- [ ] **Step 4: Run** full API suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(concrete): withdrawals with BL numbers, remaining quantity, cancellation, delivery note data"`

---

### Task 2: `gate` module — exit scan

**Files:**
- Create: `modules/gate/{__init__.py, service.py, schemas.py, api.py}`, `tests/gate/test_gate_api.py`
- Modify: `main.py`

**Interfaces:**
- Consumes: `lock_withdrawal_by_number`, `find_by_number`, `mark_exited`, `WithdrawalStatus`, `Withdrawal` (concrete); `ensure_plant_access`, `require_roles` (identity); `day_bounds_utc`, `algiers_day`, `now_utc` (clock).
- Produces:
  - `record_exit(db, number: str, actor) -> Withdrawal` — normalise (`strip().upper()`); `lock_withdrawal_by_number` (None → `GateError("withdrawal_not_found")` 404); `ensure_plant_access(actor, w.plant_id)`; `exited` → 409 `already_exited`; `cancelled` → 409 `withdrawal_cancelled`; `mark_exited`.
  - `lookup(db, number, actor) -> Withdrawal` (same normalisation and checks except status).
  - Routes (`require_roles(GATE_GUARD)`): `POST /api/gate/exits` `{number: 1–40}` → 200 `ExitOut{number, order_number, plant_code, customer_name | internal_recipient, destination, product_code, quantity_m3, truck, driver, status, exited_at, exited_by_name}`; `GET /api/gate/withdrawals/{number}` → `ExitOut`; `GET /api/gate/exits?day=` (default today Algiers) → `list[ExitOut]` exited that day in the guard's Plants, newest first.

- [ ] **Step 1: Write the failing tests**

```python
def test_scan_marks_exited_once(guard_client, agent_client, ...):
    w = make_withdrawal(...)                                     # BL-P1-2026-000001
    r = guard_client.post("/api/gate/exits", json={"number": " bl-p1-2026-000001 "})
    assert (r.status_code, r.json()["status"]) == (200, "exited") and r.json()["exited_at"]
    again = guard_client.post("/api/gate/exits", json={"number": "BL-P1-2026-000001"})
    assert (again.status_code, again.json()) == (409, {"detail": "already_exited"})
    assert guard_client.get("/api/gate/withdrawals/BL-P1-2026-000001").json()["exited_at"] == r.json()["exited_at"]

def test_cancelled_unknown_and_other_plant(...): ...   # 409 withdrawal_cancelled; 404 withdrawal_not_found; P2 guard → 403 plant_forbidden

def test_todays_exits_list(guard_client, freezer, ...): ...   # exit at 23:30 UTC belongs to next Algiers day

def test_only_gate_guard_scans(agent_client): ...   # 403 forbidden_role
```

- [ ] **Step 2: Run** `uv run pytest tests/gate -v` → FAIL
- [ ] **Step 3: Implement** module, mount router.
- [ ] **Step 4: Run** full API suite (incl. `test_architecture.py`) → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(gate): delivery note exit scan, double scan refused, today's exits"`

---

### Task 3: Quantity increase — request, Payment Confirmation, internal approval

**Files:**
- Create: `modules/concrete/changes.py`, `alembic/versions/0016_order_changes.py` (creates `order_increase` and `adjustment`, and the `order_credit` check — Task 4 uses the last two), `tests/concrete/test_quantity_changes.py` (increase part), `tests/cashdesk/test_increase_confirmation.py`
- Modify: `modules/concrete/{models.py, schemas.py, api.py, __init__.py}`, `modules/accounts/models.py`, `modules/cashdesk/{confirmations.py, schemas.py, api.py}`

**Interfaces:**
- Consumes: Task 1 (`refresh_status`, `withdrawn_m3`), `pricing.quote`, `pricing.Prices` (as `change_discount` builds them from stored columns — extract a shared `stored_prices(order)` helper in `orders.py` and reuse it), cashdesk `unused_override`, `lock_account`, `balance`, `post_entry`.
- Produces:
  - Table `order_increase(id, order_id fk, quantity_m3 numeric(8,2) check > 0, new_quantity_m3, amount_ttc numeric(14,2) null, status varchar(12) check in ('pending','confirmed','cancelled'), requested_by, requested_by_name, requested_at, decided_by null, decided_by_name null, decided_at null)`; partial unique index `(order_id) where status = 'pending'`.
  - Table `adjustment(id, order_id fk, withdrawal_id fk, quantity_returned_m3 numeric(8,2) default 0 check ≥ 0, credit_amount numeric(14,2) default 0 check ≥ 0, reason varchar(500), manager_id, manager_name, created_at, check (quantity_returned_m3 > 0 or credit_amount > 0))`.
  - Account check `account_entry_credit_positive`: `kind <> 'order_credit' or amount > 0` (ALTER on `account_entry`, run as owner in the migration).
  - `request_increase(db, order_id, *, quantity_m3, actor) -> OrderIncrease` — `lock_order`; status `open | in_progress | completed` (409 `order_not_changeable`); existing pending → 409 `increase_pending`; for sales `amount_ttc = quote(new).total_ttc − order.total_ttc` (`total_too_large` guard).
  - `cancel_increase(db, increase_id, actor)`; `pending_increase(db, order_id) -> OrderIncrease | None`; `apply_increase(db, order, increase, actor) -> None` (sets `quantity_m3`, recomputed totals, `confirmed`, `decided_*`, `refresh_status`) — used by cashdesk and by `approve_increase`.
  - `approve_increase(db, increase_id, actor)` (Manager, Internal Orders only; sale → 422 `not_internal`).
  - cashdesk: `increase_preview(db, increase_id, actor) -> PaymentPreview` (same shape, `total_ttc` = `amount_ttc`); `confirm_increase(db, increase_id, actor)` — same order of work as `confirm_payment` with `amount_ttc` instead of `total_ttc`; consumes the Order's unused Override; `grant_override` also accepts an Order with a pending increase.
  - `OrderOut` gains `pending_increase: {id, quantity_m3, new_quantity_m3, amount_ttc, requested_by_name, requested_at} | null`.
  - Routes: `POST /api/orders/{id}/increases` `{quantity_m3}` (`COMMERCIAL_AGENT, MANAGER`) → 201; `POST /api/order-increases/{id}/cancel` (`COMMERCIAL_AGENT, MANAGER`); `POST /api/order-increases/{id}/approve` (`MANAGER`); `GET /api/order-increases?status=pending&order=asc&limit=` (`CASHIER, MANAGER`, own Plants) → list for the cashier queue; `GET /api/order-increases/{id}/payment` and `POST /api/order-increases/{id}/confirm-payment` (cashdesk; `CASHIER` for confirm).

- [ ] **Step 1: Write the failing tests**

```python
def test_increase_charges_the_quote_difference(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)          # 2.00 m³, total 23324.00
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert (inc["new_quantity_m3"], inc["amount_ttc"]) == ("3.00", "11662.00")
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r.status_code == 200
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["quantity_m3"], o2["total_ttc"], o2["pending_increase"]) == ("3.00", "34986.00", None)
    charges = [e["amount"] for e in cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"] if e["kind"] == "order_charge"]
    assert sorted(charges) == ["-11662.00", "-23324.00"]

def test_increase_respects_credit_limit_and_override(...): ...
    # balance exactly fits → ok; one cent short → 409 credit_limit_exceeded, nothing posted, increase still pending;
    # manager override → confirm passes, override used

def test_one_pending_increase(...): ...   # second request → 409 increase_pending; cancel → new request allowed

def test_completed_order_reopens_after_increase(...): ...   # withdraw all → completed; increase confirmed → in_progress

def test_internal_increase_needs_manager(...): ...   # cashier confirm → 422 not_sale; manager approve → quantity updated, no ledger entry

def test_closed_order_cannot_increase(...): ...   # 409 order_not_changeable
```

- [ ] **Step 2: Run** `uv run pytest tests/concrete/test_quantity_changes.py tests/cashdesk/test_increase_confirmation.py -v` → FAIL
- [ ] **Step 3: Implement** migration, models, `changes.py`, cashdesk extension, routes.
- [ ] **Step 4: Run** full API suite (incl. `test_app_role.py`) → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat: quantity increase with payment confirmation for the difference, internal approval"`

---

### Task 4: Reduction, early close, Adjustments; void Overrides; own ceiling

**Files:**
- Create: `modules/concrete/adjustments.py`, `tests/concrete/test_adjustments.py`
- Modify: `modules/concrete/{changes.py, orders.py, withdrawals.py, schemas.py, api.py, __init__.py}`, `modules/cashdesk/{confirmations.py, __init__.py}`, `modules/identity/{api_auth.py, schemas.py}`, `tests/concrete/test_quantity_changes.py`

**Interfaces:**
- Consumes: Tasks 1, 3; `post_entry`, `EntryKind.ORDER_CREDIT`, `EntryKind.ADJUSTMENT`, `lock_account` (accounts); `get_role_ceiling` (identity).
- Produces:
  - `reduce_quantity(db, order_id, *, new_quantity_m3, reason, actor) -> Order` — Manager; `lock_order`; status `open | in_progress` (409 `order_not_changeable`); no pending increase (409 `increase_pending`); `withdrawn ≤ new < quantity_m3` (422 `quantity_below_withdrawn` / `quantity_not_reduced`); recompute totals; sale → `post_entry(ORDER_CREDIT, +delta, label=number, ref_type="order")`; `refresh_status`; audit `order.quantity_reduced` `{"number", "from", "to", "credit"}`.
  - `close_early(db, order_id, *, reason, actor) -> Order` — Manager; status `open | in_progress` (409); no `created` Withdrawal (409 `withdrawals_pending`); no pending increase; withdrawn = 0 → credit full `total_ttc`, totals unchanged; else reduce to withdrawn; status `closed_early`, `closed_at`; audit `order.closed_early` `{"number", "withdrawn_m3", "credit", "reason"}`; calls the cashdesk hook to void an unused Override.
  - `create_adjustment(db, withdrawal_id, *, quantity_returned_m3, credit_amount, reason, actor) -> Adjustment` — Manager; `lock_order` → lock withdrawal; status `exited` (409 `withdrawal_not_exited`); `quantity_returned_m3 ≤` that Withdrawal's quantity minus already-returned (422 `quantity_returned_too_large`); `credit_amount > 0` only for sales (422 `not_sale`), `≤ total_ttc` (422 `credit_too_large`) → `post_entry(ADJUSTMENT, +credit, label=withdrawal.number, ref_type="adjustment", note=reason)`; `refresh_status` (a `completed` Order with returned quantity goes back to `in_progress`); audit `adjustment.created` `{"order_number", "withdrawal_number", "quantity_returned_m3", "credit_amount", "reason"}`.
  - `withdrawn_m3` now subtracts Adjustments' returned quantity.
  - Overrides without an import cycle (cashdesk imports concrete, so concrete never imports cashdesk): concrete exports `register_close_hook(fn: Callable[[Session, Order, CurrentUser], None]) -> None`; `cancel_order` and `close_early` call every registered hook inside the same transaction after changing the status. cashdesk's `__init__.py` registers `void_unused_override(db, order, actor)` (marks the unused Override used with `debt_after = null`, audit `override.voided` `{"number"}`). Test that cancelling or closing an Order with an unused Override voids it.
  - `GET /api/auth/me/ceiling` (any logged-in user) → `{credit_limit_max, discount_max_pct}` of the caller's role (`null` = unlimited).
  - Routes: `POST /api/orders/{id}/reduce` `{new_quantity_m3, reason}`; `POST /api/orders/{id}/close` `{reason}`; `POST /api/withdrawals/{id}/adjustments` `{quantity_returned_m3 (2-decimal string, 0–9999.99, default "0.00"), credit_amount: Money (default "0.00"), reason 3–500}` (both zero → 422 `adjustment_empty`); `GET /api/orders/{id}/adjustments` — first three `MANAGER`, the list `COMMERCIAL_AGENT, CASHIER, MANAGER`.

- [ ] **Step 1: Write the failing tests**

```python
def test_close_early_credits_unwithdrawn_value_and_keeps_pump_travel(...):
    o = confirmed_order(..., collected=False, with_pump=True, km=10)            # 2.00 m³, total_ttc 29274.00
    w = withdraw(o, "0.50"); exit_(w)
    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier terminé"})
    assert (r.json()["status"], r.json()["quantity_m3"], r.json()["total_ttc"]) == ("closed_early", "0.50", "8211.00")
    e = entries(customer)[0]
    assert (e["kind"], e["amount"], e["label"]) == ("order_credit", "21063.00", o["number"])

def test_close_early_with_nothing_withdrawn_credits_everything(...): ...   # credit 29274.00, status closed_early
def test_close_refused_with_unexited_withdrawal(...): ...                  # 409 withdrawals_pending
def test_reduce_quantity(...): ...   # 2.00 → 1.00 (collected, admixture): credit 11662.00; below withdrawn → 422 quantity_below_withdrawn
def test_adjustment_returns_quantity_and_credits(...): ...
    # withdraw all 2.00, exit; adjustment returned 0.50 + credit 1000.00 → order in_progress, remaining 0.50,
    # ledger adjustment +1000.00 label BL-…; returned 1.60 more → 422 quantity_returned_too_large
def test_adjustment_needs_exited_withdrawal(...): ...   # created → 409 withdrawal_not_exited; agent → 403 forbidden_role
def test_unused_override_voided_on_cancel_and_close(...): ...   # audit override.voided; preview after cancel → 409
def test_me_ceiling(agent_client, db): ...   # discount_max_pct "5.00" after setting it; admin → nulls
```

- [ ] **Step 2: Run** `uv run pytest tests/concrete tests/cashdesk tests/identity -v` → FAIL
- [ ] **Step 3: Implement** services, routes, override voiding without an import cycle, `me/ceiling`.
- [ ] **Step 4: Run** full API suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(concrete): reduction, early close with credit, adjustments after exit; void unused overrides"`

---

### Task 5: Web — Withdrawals on the Order page and Delivery Note print

**Files:**
- Create: `src/orders/{WithdrawalsCard, WithdrawalForm}.tsx` + tests, `src/withdrawals/{DeliveryNotePage.tsx, deliveryNote.css, Barcode.tsx}` + `DeliveryNotePage.test.tsx`
- Modify: `apps/web/package.json` (`jsbarcode@3.11.6`, exact version), `src/orders/{OrderPage.tsx, queries.ts}`, `src/App.tsx`, `src/i18n/fr.json`, `src/test/server.ts`; regenerate `packages/contracts`

**Interfaces:**
- Consumes: Task 1 endpoints; `formatDateTime`, `parseDecimalInput`.
- Produces:
  - **WithdrawalsCard** on OrderPage (all desk roles; actions agent/manager): *Commandé / Retiré / Restant* (m³), table (*N° BL, Date, Quantité, Camion, Chauffeur, Statut*, status badges *Créé / Sorti / Annulé*), row actions *Bon* (opens the note) and *Annuler* (created only; reason modal). *Nouveau bon* (open/in_progress, remaining > 0) opens **WithdrawalForm**: *Quantité (m³)* (≤ remaining, ambiguous input refused), *Camion*, *Chauffeur*; on 201 navigate to `/withdrawals/<id>/note`.
  - **DeliveryNotePage** at `/withdrawals/:id/note` (agent, cashier, manager, gate_guard, admin): A5 layout like the Receipt (`@page { size: A5; margin: 8mm }`, shell hidden in print), company name, "BON DE LIVRAISON", number in large text, **Barcode** (Code128 SVG of the number via `jsbarcode`, `displayValue: false`), date/time, Plant, Order number, Customer (name, phone) or recipient, destination, product, admixture, quantity, truck, driver, *Livré* / *Enlèvement client*, *Pompe*, signature boxes *Le chauffeur* / *Le client*; "ANNULÉ" banner when cancelled; *Imprimer* calls `window.print()`.
  - i18n: `withdrawals.*`, `withdrawalStatus.*`, `deliveryNote.*`, `errors.*` for Task 1–4 codes.

- [ ] **Step 1: Write the failing tests**

```tsx
it("shows ordered, withdrawn and remaining", async () => {});
it("withdrawal above remaining is blocked before sending", async () => {});
it("successful withdrawal opens the delivery note", async () => { /* POST 201 → note shows BL-P1-2026-000001 */ });
it("delivery note renders a Code128 barcode of the number", async () => { /* svg present; jsbarcode called with the number */ });
it("cancelled note shows ANNULÉ", async () => {});
it("cancel asks for a reason and posts it", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/orders src/withdrawals` → FAIL
- [ ] **Step 3: Implement** `pnpm --filter web add jsbarcode@3.11.6` (+ `@types/jsbarcode` only if the package lacks types), `pnpm gen:contracts`, components, route, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS; a second `pnpm gen:contracts` leaves `packages/contracts` unchanged.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): withdrawals on the order page and barcoded A5 delivery note"`

---

### Task 6: Web — gate scan screen

**Files:**
- Create: `src/gate/GatePage.tsx` + `GatePage.test.tsx`
- Modify: `src/App.tsx`, `src/layout/nav.ts` (+ `AppShell.test.tsx`), `src/home/HomePage.tsx` (gate guard lands on `/gate`), `src/i18n/fr.json`, `src/test/server.ts`

**Interfaces:**
- Consumes: Task 2 endpoints.
- Produces:
  - Route `/gate` (`gate_guard`, `admin`); gate guard menu *Sortie* (`/gate`) and home redirects there.
  - **GatePage:** one large autofocused input *Scanner le bon de livraison*; Enter submits; after every result the input clears and refocuses. Success → green card *Sortie enregistrée à HH:mm* with BL, Order, Customer/recipient, destination, product, quantity, truck, driver. 409 `already_exited` → fetch `GET /api/gate/withdrawals/{number}` and show a red card *Déjà sortie à HH:mm* with the same details. 409 `withdrawal_cancelled`, 404, 403 → red card with the French error. Below: *Sorties du jour* table (*Heure, N° BL, Client, Camion, Quantité*), refreshed after each scan.

- [ ] **Step 1: Write the failing tests**

```tsx
it("Enter submits the scanned number and shows the green card", async () => {});
it("second scan shows Déjà sortie with the first exit time", async () => {});
it("cancelled delivery note shows the French error", async () => {});
it("input is cleared and focused after each scan", async () => {});
it("gate guard menu shows Sortie and home goes to /gate", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/gate src/layout src/home` → FAIL
- [ ] **Step 3: Implement** page, route, menu, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(web): gate exit scan screen"`

---

### Task 7: Web — quantity changes, Adjustments, Cashier increase confirmation, discount hint

**Files:**
- Create: `src/orders/{QuantityActions, AdjustmentModal}.tsx` + tests
- Modify: `src/orders/{OrderPage, OrderForm, WithdrawalsCard, queries}.tsx`, `src/cash/{ConfirmationsPage, PaymentPanel}.tsx` (+ tests), `src/i18n/fr.json`, `src/test/server.ts`

**Interfaces:**
- Consumes: Task 3–4 endpoints, `GET /api/auth/me/ceiling`.
- Produces:
  - **QuantityActions** on OrderPage: *Augmenter la quantité* (agent, manager; open/in_progress/completed; modal with m³ to add, shows the API's `amount_ttc` after creation); pending increase banner (*Augmentation de N m³ en attente — X DZD*) with *Annuler* (agent, manager) and, for Internal Orders, *Approuver* (manager); *Réduire la quantité* and *Clôturer la commande* (manager; modals with reason, showing withdrawn/remaining and the confirmation that the unwithdrawn value will be credited).
  - **AdjustmentModal** from an exited row of WithdrawalsCard (manager): *Quantité retournée (m³)*, *Avoir (DZD)*, *Motif*; at least one amount; ambiguous input refused.
  - Cashier: ConfirmationsPage gets a second section *Augmentations à confirmer* (`GET /api/order-increases?status=pending&order=asc&limit=200`, with the truncation hint); PaymentPanel works for an increase (preview/confirm endpoints of the increase; same over-limit message, Override line and confirm modal refetch as in Plan 3).
  - OrderForm shows *Remise max : N %* from `/api/auth/me/ceiling` (hidden when null).

- [ ] **Step 1: Write the failing tests**

```tsx
it("agent requests an increase and sees the pending banner with the amount", async () => {});
it("manager closes early: reason required, posts it", async () => {});
it("adjustment needs a reason and at least one amount; '1.005' refused", async () => {});
it("cashier sees pending increases and confirms one", async () => {});
it("over-limit increase without override disables confirm", async () => {});
it("order form shows the discount ceiling hint", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/orders src/cash` → FAIL
- [ ] **Step 3: Implement** components, queries (invalidate orders, increases and Customer account keys), translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(web): quantity increase/reduction, early close, adjustments, cashier increase confirmation"`

---

### Task 8: Docs and end-to-end check

**Files:**
- Create: `infrastructure/docker/walk-plan4.sh` (asserting, self-contained, like `walk-plan3.sh`; prints `WALK OK`)
- Modify: `docs/architecture/overview.md` (§5 `withdrawal`, `order_increase`, `adjustment` as built; §6 increase/reduction/early-close money rule with the quote-difference formula; §7 lock order incl. withdrawal row; note paper fallback moved to Plan 5), `README.md` (gate screen, Delivery Note, new actions per role)

- [ ] **Step 1: Rebuild prod stack** on a throwaway project (`docker compose -p oualimp-p4 …`) and run `smoke.sh` → passes.
- [ ] **Step 2: Write and run `walk-plan4.sh`:** admin sets up P1, B25 + Price List, agent/cashier/manager/guard (P1); agent creates Customer + Order 2.00 m³ collected, no Admixture (B25 9000.00 → 21 420.00); +1.00 m³ increase charges 10 710.00; cashier deposits and confirms; agent withdraws 1.50 → `BL-P1-<year>-000001`; withdrawal of 0.51 → 409; guard scans (lower-case input) → exited; second scan → 409 `already_exited`; agent requests +1.00, cashier confirms; manager closes early after a second 0.50 Withdrawal exits → `order_credit` posted, status `closed_early`; manager adjustment with credit 100.00 on the first BL; account balance matches the expected sum; `audit-verify` → chain intact; `down -v` afterwards.
- [ ] **Step 3: Update docs** as listed.
- [ ] **Step 4: Run** `pnpm test:api && pnpm --filter web test && pnpm --filter web typecheck` → all PASS.
- [ ] **Step 5: Commit** — `git commit -m "docs: plan 4 withdrawals, gate, quantity changes; walk script"`

---

## Done when

- All suites and typecheck pass; `test_architecture.py` shows no cross-module internal imports (and no `concrete → cashdesk` import); `test_app_role.py` passes with every new table granted; `walk-plan4.sh` prints `WALK OK` on a throwaway prod-like stack.
- Next: write Plan 5 (Dashboard, import, ops): dashboard aggregates, Customer + Opening Balance import, backups, production runbook, and the paper Delivery Note fallback.
