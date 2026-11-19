# Plan 3 — Pricing & Orders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Admin maintains Products, Admixtures and per-Plant Price Lists; a Commercial Agent takes a concrete Order (or an Internal Order) at one of their Plants with a live price quote and a discount within their ceiling; the Cashier confirms payment, which charges the Customer Account within the Credit Limit or with a Manager's Override; a Manager approves Internal Orders and raises discounts beyond an agent's ceiling.

**Architecture:** Two new backend modules — `pricing` (catalogue, immutable dated Price Lists, a pure quote function) and `concrete` (Orders, Internal Orders, their status) — plus Payment Confirmation and Overrides in `cashdesk`, which reaches Orders only through `oualimp.modules.concrete`. Identity gains one Plant-access check used by every Order route. The web app gets admin catalogue/Price List pages, Order pages for agents and managers, and a cashier confirmation screen.

**Tech Stack:** unchanged from Plan 2 (FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16; React, Mantine, TanStack Query, i18next, MSW). No new dependency.

**Spec:** `docs/architecture/overview.md` (§4 `pricing`/`concrete`/`cashdesk`, §5 product…override, §6 Pricing + Money + Concrete flow, §7 Audit, §8 row 3) + `GLOSSARY.md` (Concrete sales; Override, Payment Confirmation) + `docs/adr/0002-customer-account-ledger.md`.

## Global Constraints

Plans 1–2 Global Constraints still apply (`/api` prefix, `{"detail": "<code>"}` errors, French only in `fr.json`, UUIDv4 keys, `timestamptz` UTC, `numeric(14,2)` money as 2-decimal strings via `oualimp.money`, module imports only via `oualimp.modules.<name>`, every new table granted to `oualimp_app`, services never commit). In addition:

- Pricing formulas (overview §6), exact:
  - `unit_price_ht = product_m3 + (collected ? 0 : km × transport_km) + admixture_m3 + (with_pump ? pump_m3 : 0)`
  - `pump_travel_ht = with_pump ? km × pump_km : 0` (once per Order)
  - `total_ht = round_cents((unit_price_ht × quantity_m3 + pump_travel_ht) × (100 − discount_pct) / 100)`
  - `vat = round_cents(total_ht × vat_rate / 100)`; `total_ttc = total_ht + vat`; `vat_rate = 19.00`
  - `round_cents` = `quantize(Decimal("0.01"), ROUND_HALF_UP)`. All arithmetic in `Decimal`, never float.
- Prices are copied onto the Order when it is taken; later Price List changes never affect it.
- Percent in and out of the API is a 2-decimal string `"5.00"`, 0–100 (`Percent` in `oualimp.money`, same "at most 2 places" input rule as `Money`).
- Quantities: `quantity_m3` 2-decimal string, `> 0`, `≤ 9999.99`. `km`: integer 0–500.
- Ledger: Payment Confirmation posts one `order_charge` of `−total_ttc`, `label` = Order number, `ref_type="order"`. Allowed when `balance − total_ttc ≥ −credit_limit`, otherwise only with an Override.
- Lock order (extends Plan 2's): cashier → **order row** → Customer account (`lock_account`) → number counter (`next_number`) → audit. Never lock an Order after an account.
- Document numbers: Orders `CMD-<PLANT>-YYYY-NNNNNN` (per Plant, yearly, gapless, via `next_number("CMD", plant_code=…)`), taken only after validation.
- Order status values (exact): `awaiting_confirmation`, `open`, `in_progress`, `completed`, `closed_early` (Plan 3 uses the first two and `closed_early`; the others arrive in Plan 4). Order kinds: `sale`, `internal`.
- Audit actions added: `product.created`, `product.updated`, `admixture.created`, `admixture.updated`, `price_list.created`, `order.discount_granted`, `order.discount_changed`, `order.cancelled`, `order.internal_approved`, `override.granted`, `override.used` (money/percent as strings).
- Plant access: every Order route checks the Order's Plant against `CurrentUser.plant_ids` (Admin passes) → 403 `plant_forbidden`; list endpoints filter to the actor's Plants.
- Role access (Admin always passes `require_roles`):

  | Capability | commercial_agent | cashier | manager | gate_guard |
  |---|---|---|---|---|
  | View catalogue + current Price List of own Plants, quote | ✓ | ✓ | ✓ | — |
  | Edit catalogue, create Price Lists | — | — | — | — |
  | Create Order / Internal Order, cancel unconfirmed | ✓ | — | ✓ | — |
  | List / view Orders (own Plants) | ✓ | ✓ | ✓ | — |
  | Change discount (≤ own ceiling), approve Internal Order, grant Override | — | — | ✓ | — |
  | Payment Confirmation | — | ✓ | — | — |

## Decisions this plan makes (not fixed by the spec — review before executing)

1. **Price Lists are immutable and dated.** A new list (complete set of prices) is created per Plant with a `valid_from` day ≥ today (Algiers); the one in force is the latest `valid_from ≤ today`. No editing, no back-dating; one list per Plant per day. The admin UI pre-fills a new list from the current one. A Product missing from a list is simply not sellable at that Plant.
2. **Order numbers `CMD-<PLANT>-YYYY-NNNNNN`.** The spec has no Order number; the Cashier and the Customer need one to find an Order, and Plan 4's Delivery Notes will print it.
3. **Plant access applies to the Cashier too** (overview §4: "non-admins are limited to their assigned Plants"). A company-wide Cashier is simply assigned every Plant.
4. **Discounts.** The creator sets `discount_pct` ≤ their role's `discount_max_pct` (else 403 `discount_above_ceiling`); any non-zero discount is audited `order.discount_granted`. A Manager raises (or lowers) it on an Order still awaiting confirmation, within the Manager ceiling, audited `order.discount_changed`. A sale whose `total_ttc` would be `0.00` is refused (422 `total_not_positive`): a zero `order_charge` can't exist in the ledger.
5. **Overrides at Payment Confirmation, not Withdrawal.** The glossary's Override wording ("letting a Withdrawal exceed…") predates ADR 0002, where money moves at Payment Confirmation; this plan applies the Override there and Task 9 corrects the glossary. An Override is granted by a Manager/Admin for one Order awaiting confirmation, with a reason; at most one unused per Order; the next Payment Confirmation of that Order consumes it (recording `debt_after`) whether or not it was needed, so it never outlives that confirmation.
6. **Unconfirmed Orders can be cancelled** (agent of that Plant or Manager, with reason) → `closed_early`, audited; nothing touches the ledger. Confirmed Orders are closed early only in Plan 4 (it needs the unwithdrawn-value credit). Quantity increase is also Plan 4.
7. **km rules.** `km` (integer 1–500) is required when the Order is delivered or uses the Pump; for a collected Order without Pump it is stored as 0 (422 `km_required` otherwise). Inactive Customer → 422 `customer_inactive` at creation and at confirmation.
8. **Internal Orders** carry `internal_recipient` (text, e.g. "Sarl Ouali"), no Customer and no prices (all money columns null); a Manager of that Plant approves them (`awaiting_confirmation → open`).

## Review Focus

1. **Cent rounding.** 10.5 m³, unit 11 900.00, pump travel 1 200.00, 5 % → `total_ht = 119842.50`, VAT `22770.075 → 22770.08` (half-up, not banker's), `total_ttc = 142612.58`; the API, the stored Order and the web quote all show the same cents. (Tasks 2, 3, 7)
2. **Credit Limit boundary at confirmation.** `balance − total_ttc` exactly `−credit_limit` is accepted; one cent beyond is 409 `credit_limit_exceeded` and posts nothing; with an Override it passes and the Override is marked used. Two Cashiers confirming two Orders of the same Customer concurrently cannot both pass a limit only one fits (account lock before `balance()`). (Task 5)
3. **Price List change after the Order.** An Order taken yesterday keeps its prices after a new list takes effect today; confirmation charges the stored `total_ttc`, never a recomputation. A list dated tomorrow does not affect today's quotes. (Tasks 2, 3, 5)
4. **Plant boundaries.** An agent of P1 cannot quote, create, view or cancel at P2 (403 `plant_forbidden`, lists exclude P2); a P1 Cashier cannot confirm a P2 Order; a P1 Manager cannot approve a P2 Internal Order. (Tasks 3, 4, 5)
5. **Double actions.** Confirming an already-confirmed Order, approving twice, cancelling a confirmed Order, or a second Override → 409 with the ledger unchanged (one `order_charge` per Order). (Tasks 3, 4, 5)

---

## File Structure

```
apps/api/
  alembic/versions/0011_pricing.py, 0012_concrete.py, 0013_overrides.py
  src/oualimp/
    money.py                          # + Percent, round_cents
    main.py, all_models.py            # mount/import new modules
    modules/identity/  deps.py (+ ensure_plant_access), schemas.py (RoleCeilingIn uses Money/Percent), __init__.py
    modules/pricing/   __init__.py, models.py, catalogue.py, price_lists.py, quote.py, schemas.py, api.py
    modules/concrete/  __init__.py, models.py, errors.py, orders.py, schemas.py, api.py
    modules/cashdesk/  confirmations.py (new), models.py (+ Override), schemas.py, api.py, __init__.py
  tests/
    pricing/test_catalogue_api.py, test_price_lists_api.py, test_quote.py
    concrete/helpers.py, test_orders_api.py, test_order_manager_actions.py
    cashdesk/test_payment_confirmation.py
    identity/test_plant_access.py
apps/web/src/
  admin/ CataloguePage.tsx, PriceListsPage.tsx (+ tests)
  orders/ OrdersPage.tsx, OrderForm.tsx, OrderPage.tsx, QuoteCard.tsx, queries.ts (+ tests)
  cash/ ConfirmationsPage.tsx, PaymentPanel.tsx (+ tests)
  layout/nav.ts, App.tsx, i18n/fr.json, test/server.ts
infrastructure/docker/walk-plan3.sh
docs/architecture/overview.md, GLOSSARY.md, README.md
```

---

### Task 1: `pricing` catalogue — Products and Admixtures; `Percent`; Plant access check

**Files:**
- Create: `modules/pricing/{__init__.py, models.py, catalogue.py, schemas.py, api.py}`, `alembic/versions/0011_pricing.py` (creates `product`, `admixture`, `price_list`, `price_item`; Task 2 uses the last two), `tests/pricing/test_catalogue_api.py`, `tests/identity/test_plant_access.py`
- Modify: `money.py`, `modules/identity/{deps.py, schemas.py, __init__.py}`, `main.py`, `all_models.py`

**Interfaces:**
- Produces:
  - `oualimp.money`: `Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), _input, _as_string]`; `round_cents(value: Decimal) -> Decimal` (`ROUND_HALF_UP`, `+ 0`).
  - `RoleCeilingIn` uses `Money` and `Percent` (closes the Plan 2 parked gap: `"150.000"` → 422).
  - `oualimp.modules.identity.ensure_plant_access(actor: CurrentUser, plant_id: UUID) -> None` — Admin passes; else `plant_id in actor.plant_ids` or `HTTPException(403, "plant_forbidden")`. Exported, with `get_plant(db, plant_id) -> Plant` (raises `HTTPException(404, "plant_not_found")`), so `pricing`/`concrete` never query the `plant` table themselves.
  - Tables: `product(id, code varchar(10) unique check '^[A-Z0-9-]{1,10}$', name varchar(120), active bool default true, created_at)`; `admixture(id, name varchar(120) unique, dosage varchar(60) null, active, created_at)`; `price_list(id, plant_id fk, valid_from date, created_by uuid, created_by_name varchar(120), created_at, unique(plant_id, valid_from))`; `price_item(id, price_list_id fk on delete restrict, kind varchar(16), ref_id uuid null, amount numeric(14,2) check ≥ 0, unique nulls not distinct (price_list_id, kind, ref_id))`; append-only triggers + `REVOKE UPDATE, DELETE, TRUNCATE … FROM oualimp_app` on `price_list` and `price_item`.
  - `class PriceKind(StrEnum)`: `product_m3, admixture_m3, transport_km, pump_m3, pump_km`.
  - Catalogue service (exported): `get_product(db, id) -> Product`, `get_admixture(db, id) -> Admixture` (raise `PricingError("product_not_found" | "admixture_not_found")`).
  - Routes: `GET /api/products?include_inactive=false`, `GET /api/admixtures?…` (`COMMERCIAL_AGENT, CASHIER, MANAGER`); `POST /api/products` `{code, name}`, `PATCH /api/products/{id}` `{name?, active?}`, same for admixtures `{name, dosage?}` (Admin only). Code upper-cased and trimmed; 409 `product_code_taken` / `admixture_name_taken`; audit `product.created|updated`, `admixture.created|updated` (`changes()` helper).

- [ ] **Step 1: Write the failing tests**

```python
def test_admin_creates_product_agent_lists_it(admin_client, agent_client):
    r = admin_client.post("/api/products", json={"code": " b25 ", "name": "Béton B25"})
    assert (r.status_code, r.json()["code"]) == (201, "B25")
    assert [p["code"] for p in agent_client.get("/api/products").json()] == ["B25"]

def test_agent_cannot_edit_catalogue(agent_client):
    assert agent_client.post("/api/products", json={"code": "B30", "name": "x"}).json() == {"detail": "forbidden_role"}

def test_duplicate_code_and_inactive_hidden(admin_client): ...
    # second B25 → 409 product_code_taken; PATCH active=false → GET /api/products omits it, ?include_inactive=true shows it

def test_admixture_create_audited(admin_client): ...  # newest audit event action "admixture.created"

def test_ceiling_refuses_ambiguous_amount(admin_client):
    r = admin_client.put("/api/admin/role-ceilings/commercial_agent", json={"credit_limit_max": "150.000", "discount_max_pct": "5.00"})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})

# tests/identity/test_plant_access.py — unit, CurrentUser built directly
def test_plant_access(): ...
    # admin with no plants passes; agent with {p1} passes p1, raises HTTPException 403 "plant_forbidden" for p2
```

- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/pricing tests/identity -v` → FAIL
- [ ] **Step 3: Implement** `Percent`/`round_cents`, `ensure_plant_access`, models, migration, catalogue service, router; mount.
- [ ] **Step 4: Run** full suite (incl. `test_app_role.py`, `test_architecture.py`, `test_routes_require_login.py`) → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(pricing): products and admixtures catalogue; Percent; plant access check"`

---

### Task 2: Price Lists and the quote function

**Files:**
- Create: `modules/pricing/{price_lists.py, quote.py}`, `tests/pricing/test_price_lists_api.py`, `tests/pricing/test_quote.py`
- Modify: `modules/pricing/{schemas.py, api.py, __init__.py}`

**Interfaces:**
- Consumes: `ensure_plant_access`, `require_roles` (identity), `algiers_day`, `now_utc` (clock), `round_cents`, `Money`, `Percent` (money), `record_event` (audit).
- Produces:
  - `@dataclass(frozen=True) class Prices`: `price_list_id: UUID, product_m3: Decimal, admixture_m3: Decimal | None, transport_km: Decimal, pump_m3: Decimal, pump_km: Decimal`.
  - `@dataclass(frozen=True) class Quote`: `unit_price_ht, pump_travel_ht, total_ht, vat_rate, vat, total_ttc: Decimal`.
  - `VAT_RATE = Decimal("19.00")`.
  - `quote(prices: Prices, *, km: int, collected: bool, with_pump: bool, quantity_m3: Decimal, discount_pct: Decimal) -> Quote` — pure, formulas from Global Constraints.
  - `current_prices(db, plant_id: UUID, product_id: UUID, admixture_id: UUID | None, *, on: date) -> Prices` — list with greatest `valid_from ≤ on`; raises `PricingError("no_price_list")`, `("product_not_priced")`, `("admixture_not_priced")`, `("product_inactive")`, `("admixture_inactive")`.
  - `create_price_list(db, plant_id, *, valid_from: date, transport_km, pump_m3, pump_km: Decimal, products: dict[UUID, Decimal], admixtures: dict[UUID, Decimal], actor) -> PriceList` — 422 `valid_from_in_past` (before today Algiers), 409 `price_list_exists`, 422 `products_required` (empty), unknown ids → 404 `product_not_found`/`admixture_not_found`; audit `price_list.created` `{"plant_id", "valid_from", "transport_km", "pump_m3", "pump_km", "products": {code: amount}, "admixtures": {name: amount}}`.
  - Routes:
    - `GET /api/plants/{plant_id}/price-lists` (Admin) → `list[PriceListOut]` newest `valid_from` first; `POST` same path (Admin) body `PriceListIn{valid_from, transport_km, pump_m3, pump_km: Money, products: [{product_id, amount: Money}], admixtures: [{admixture_id, amount: Money}]}` → 201.
    - `GET /api/plants/{plant_id}/price-list/current` (`COMMERCIAL_AGENT, CASHIER, MANAGER`; `ensure_plant_access`) → `PriceListOut{id, plant_id, valid_from, transport_km, pump_m3, pump_km, products: [{product_id, code, name, amount}], admixtures: [{admixture_id, name, dosage, amount}], created_by_name, created_at}` (inactive catalogue items omitted); 404 `no_price_list`.

- [ ] **Step 1: Write the failing tests**

```python
P = Prices(price_list_id=uuid4(), product_m3=Decimal("9000.00"), admixture_m3=Decimal("800.00"),
           transport_km=Decimal("50.00"), pump_m3=Decimal("1500.00"), pump_km=Decimal("100.00"))

def test_quote_rounds_half_up():
    q = quote(P, km=12, collected=False, with_pump=True, quantity_m3=Decimal("10.5"), discount_pct=Decimal("5"))
    assert (q.unit_price_ht, q.pump_travel_ht, q.total_ht, q.vat, q.total_ttc) == (
        Decimal("11900.00"), Decimal("1200.00"), Decimal("119842.50"), Decimal("22770.08"), Decimal("142612.58"))

def test_collected_has_no_transport_and_no_pump_travel_without_pump():
    q = quote(P, km=0, collected=True, with_pump=False, quantity_m3=Decimal("2"), discount_pct=Decimal("0"))
    assert (q.unit_price_ht, q.pump_travel_ht, q.total_ttc) == (Decimal("9800.00"), Decimal("0.00"), Decimal("23324.00"))

def test_no_admixture():
    q = quote(replace(P, admixture_m3=None), km=10, collected=False, with_pump=False, quantity_m3=Decimal("1"), discount_pct=Decimal("0"))
    assert q.unit_price_ht == Decimal("9500.00")

# test_price_lists_api.py — fixtures: plant P1, products B25/B30, admixture "Plastifiant"
def test_current_list_is_latest_valid_from_not_future(admin_client, agent_client, freezer, plant, b25): ...
    # freezer 2026-11-18: create lists valid 2026-11-18 (B25 9000.00) and 2026-11-20 (B25 9500.00)
    # agent GET current → 9000.00; freezer 2026-11-20 → 9500.00

def test_cannot_backdate_or_duplicate(admin_client, plant, b25, freezer): ...
    # valid_from yesterday → 422 valid_from_in_past; same day twice → 409 price_list_exists

def test_agent_of_other_plant_forbidden(agent_client, db): ...   # plant P2 → 403 plant_forbidden

def test_price_rows_are_append_only(db, ...): ...  # update price_item → DBAPIError "append-only"

def test_price_list_created_is_audited(admin_client, ...): ...  # data products == {"B25": "9000.00"}
```

- [ ] **Step 2: Run** `uv run pytest tests/pricing -v` → FAIL
- [ ] **Step 3: Implement** `quote.py`, `price_lists.py`, schemas, routes; export `Prices`, `Quote`, `VAT_RATE`, `quote`, `current_prices`, `PricingError`, `get_product`, `get_admixture`.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(pricing): dated immutable price lists per plant and the quote function"`

---

### Task 3: `concrete` — Orders and Internal Orders: quote, create, list, view, cancel

**Files:**
- Create: `modules/concrete/{__init__.py, models.py, errors.py, orders.py, schemas.py, api.py}`, `alembic/versions/0012_concrete.py`, `tests/concrete/{helpers.py, test_orders_api.py}`
- Modify: `main.py`, `all_models.py`

**Interfaces:**
- Consumes: `current_prices`, `quote`, `VAT_RATE`, `get_product`, `get_admixture`, `PricingError` (pricing); `get_customer`, `CustomerError` (customers); `ensure_plant_access`, `get_role_ceiling`, `get_plant` (identity — Task 1 exports `get_plant(db, plant_id) -> Plant`, 404 `plant_not_found`); `next_number` (numbering); `record_event` (audit); `now_utc`, `algiers_day` (clock); `Money`, `Percent`, `round_cents`, `MAX_AMOUNT` (money).
- Produces:
  - `class OrderKind(StrEnum)`: `sale, internal`; `class OrderStatus(StrEnum)`: the five values.
  - Table `concrete_order(id, number varchar(24) unique, plant_id fk, kind, customer_id fk null, internal_recipient varchar(120) null, destination varchar(200), km int check 0–500, product_id fk, admixture_id fk null, with_pump bool, collected bool, quantity_m3 numeric(8,2) check > 0, price_list_id uuid null, product_m3, admixture_m3, transport_km, pump_m3, pump_km, unit_price_ht, pump_travel_ht, total_ht, vat, total_ttc numeric(14,2) null, discount_pct numeric(5,2) default 0, vat_rate numeric(5,2) null, status, created_by uuid, created_by_name varchar(120), created_at, confirmed_by uuid null, confirmed_by_name null, confirmed_at null, cancelled_by null, cancel_reason varchar(500) null, closed_at null)`; checks: `kind='sale'` ⇔ `customer_id is not null and total_ttc is not null and internal_recipient is null`; `kind='internal'` ⇔ `customer_id is null and total_ttc is null and internal_recipient is not null`; index `(plant_id, status, created_at)`, `(customer_id)`.
  - `class OrderIn` (pydantic): `plant_id, kind, customer_id?, internal_recipient?, destination (1–200, SAFE_TEXT), km: int 0–500, product_id, admixture_id?, with_pump, collected, quantity_m3 (Decimal gt 0, le 9999.99, 2 places), discount_pct: Percent = 0`.
  - Services (exported): `quote_order(db, data: OrderIn, actor) -> Quote | None` (None for internal); `create_order(db, data: OrderIn, actor) -> Order` — validate (plant access, plant active `plant_inactive`, customer exists/active for sale, `internal_recipient_required`, `customer_required`, `km_required`, discount ≤ ceiling, prices, `total_not_positive`, `total_too_large` > `MAX_AMOUNT`) **then** `next_number("CMD", at=now, plant_code=plant.code)`, insert with copied prices; audit `order.discount_granted` `{"number", "discount_pct", "ceiling"}` when discount > 0; `get_order(db, order_id, actor) -> Order` (404 `order_not_found`, then `ensure_plant_access`); `lock_order(db, order_id, actor) -> Order` (same, `with_for_update(populate_existing=True)`); `list_orders(db, actor, *, status, plant_id, customer_id, q, limit) -> list[Order]` (actor's Plants only; `q` matches number prefix); `cancel_order(db, order_id, *, reason, actor) -> Order` (only `awaiting_confirmation`, else 409 `order_not_cancellable`; sets `closed_early`, audit `order.cancelled` `{"number", "reason"}`); `mark_confirmed(db, order: Order, actor) -> None` (sets `open`, `confirmed_*`; used by cashdesk and Task 4). `class ConcreteError(Exception)` with `.code`.
  - Routes (`/api/orders`):
    - `POST /quote` (`COMMERCIAL_AGENT, CASHIER, MANAGER`) body `OrderIn` → `QuoteOut{unit_price_ht, pump_travel_ht, total_ht, vat_rate, vat, total_ttc}` (all null for internal).
    - `POST` (`COMMERCIAL_AGENT, MANAGER`) → 201 `OrderOut`; `GET ?status=&plant_id=&customer_id=&q=&limit=50` and `GET /{id}` (`COMMERCIAL_AGENT, CASHIER, MANAGER`); `POST /{id}/cancel` `{reason 3–500}` (`COMMERCIAL_AGENT, MANAGER`).
    - `OrderOut{id, number, plant: PlantOut, kind, customer_id, customer_name, internal_recipient, destination, km, product: {id, code, name}, admixture: {id, name, dosage} | null, with_pump, collected, quantity_m3, prices: {product_m3, admixture_m3, transport_km, pump_m3, pump_km} | null, unit_price_ht, pump_travel_ht, discount_pct, total_ht, vat_rate, vat, total_ttc, status, created_by_name, created_at, confirmed_by_name, confirmed_at, cancel_reason}`.
  - Errors: 404 `order_not_found`, `customer_not_found`, `product_not_found`; 403 `plant_forbidden`, `discount_above_ceiling`; 409 `order_not_cancellable`; 422 the validation codes above plus pricing's.

- [ ] **Step 1: Write the failing tests** (`tests/concrete/helpers.py`: `priced_plant(db, code="P1") -> (plant, b25, admixture)` with the Task 2 prices `P`, valid since 2020-01-01; `order_body(plant, product, customer, **kw)`)

```python
def test_create_sale_order_copies_prices_and_numbers(agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    plant, b25, adm = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, admixture_id=str(adm.id), km=12, with_pump=True, quantity_m3="10.50"))
    o = r.json()
    assert r.status_code == 201
    assert (o["number"], o["status"], o["unit_price_ht"], o["total_ttc"]) == ("CMD-P1-2026-000001", "awaiting_confirmation", "11900.00", "150118.50")
    assert agent_client.get("/api/customers/%s/account" % customer.id).json()["balance"] == "0.00"   # nothing charged yet

def test_quote_matches_created_order(agent_client, db, customer): ...   # POST /quote then POST → same total_ttc

def test_new_price_list_does_not_change_existing_order(admin_client, agent_client, db, customer, freezer): ...
    # create order; admin creates list valid tomorrow with B25 9999.00; move to tomorrow; GET order → unchanged totals

def test_discount_above_agent_ceiling(agent_client, db, customer): ...
    # ceiling discount_max_pct 5.00: "5.00" → 201 + audit order.discount_granted; "5.01" → 403 discount_above_ceiling

def test_other_plant_is_forbidden_and_hidden(agent_client, db, customer): ...
    # P2 priced, order created there by a P2 agent: P1 agent GET /{id} → 403 plant_forbidden; GET list excludes it; POST at P2 → 403

@pytest.mark.parametrize("kw,code", [
    ({"collected": False, "km": 0}, "km_required"),
    ({"quantity_m3": "0"}, "invalid_request"),
    ({"quantity_m3": "1.005"}, "invalid_request"),
    ({"discount_pct": "100.00"}, "total_not_positive"),   # as admin (unlimited ceiling)
])
def test_validation(...): ...

def test_internal_order_has_no_price(agent_client, db): ...
    # kind internal, internal_recipient "Sarl Ouali" → 201, total_ttc None, status awaiting_confirmation; missing recipient → 422 internal_recipient_required

def test_refused_order_leaves_no_number_gap(agent_client, db, customer): ...   # km_required, then OK → ...-000001

def test_cancel_unconfirmed_only(agent_client, db, customer): ...
    # cancel → closed_early + audit order.cancelled; cancel again → 409 order_not_cancellable

def test_cashier_cannot_create(cashier_client, db, customer): ...   # 403 forbidden_role
```

The first test's `total_ttc`: unit 11 900.00 × 10.50 + 1 200.00 = 126 150.00 HT, VAT 23 968.50, TTC 150 118.50. The half-up case is pinned by `test_quote_rounds_half_up`.

- [ ] **Step 2: Run** `uv run pytest tests/concrete -v` → FAIL
- [ ] **Step 3: Implement** models, migration, `orders.py`, schemas, router; mount.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(concrete): orders and internal orders with copied prices, CMD numbers, plant access"`

---

### Task 4: Manager actions on Orders — discount change, Internal Order approval

**Files:**
- Modify: `modules/concrete/{orders.py, schemas.py, api.py, __init__.py}`
- Test: `tests/concrete/test_order_manager_actions.py`

**Interfaces:**
- Consumes: Task 3 services, `get_role_ceiling`, `quote`, `record_event`.
- Produces:
  - `change_discount(db, order_id, *, discount_pct: Decimal, actor) -> Order` — locks the Order; sale + `awaiting_confirmation` only (409 `order_not_awaiting_confirmation`); ≤ actor ceiling (403 `discount_above_ceiling`); recomputes totals with `quote()` from the **stored** prices (never the current list); `total_not_positive` rule; audit `order.discount_changed` `{"number", "from", "to", "ceiling", "total_ttc"}` only when the value changes.
  - `approve_internal(db, order_id, actor) -> Order` — locks; internal + `awaiting_confirmation` (409 `order_not_awaiting_confirmation`; sale → 422 `not_internal`); `mark_confirmed`; audit `order.internal_approved` `{"number", "internal_recipient", "quantity_m3"}`.
  - Routes: `PUT /api/orders/{id}/discount` `{discount_pct: Percent}`, `POST /api/orders/{id}/approve` — both `require_roles(MANAGER)`, `ensure_plant_access`.

- [ ] **Step 1: Write the failing tests**

```python
def test_manager_raises_discount_beyond_agent_ceiling(agent_client, manager_client, db, customer): ...
    # agent ceiling 5, manager ceiling 15: agent order at 5.00; manager PUT 12.00 → totals recomputed from stored prices
    # after a newer price list exists; audit order.discount_changed {"from": "5.00", "to": "12.00", ...}; PUT 15.01 → 403

def test_agent_cannot_change_discount(agent_client, ...): ...   # 403 forbidden_role

def test_manager_approves_internal_order_once(agent_client, manager_client, db): ...
    # approve → status open, confirmed_by_name; again → 409 order_not_awaiting_confirmation; audit order.internal_approved

def test_manager_of_other_plant_cannot_approve(db, ...): ...   # P2 manager → 403 plant_forbidden

def test_sale_order_cannot_be_approved(manager_client, ...): ...   # 422 not_internal
```

- [ ] **Step 2: Run** `uv run pytest tests/concrete/test_order_manager_actions.py -v` → FAIL
- [ ] **Step 3: Implement** services and routes.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(concrete): manager discount change and internal order approval, audited"`

---

### Task 5: `cashdesk` — Payment Confirmation and Overrides

**Files:**
- Create: `modules/cashdesk/confirmations.py`, `alembic/versions/0013_overrides.py`, `tests/cashdesk/test_payment_confirmation.py`
- Modify: `modules/cashdesk/{models.py, schemas.py, api.py, __init__.py}`

**Interfaces:**
- Consumes: `lock_order`, `get_order`, `mark_confirmed`, `OrderKind`, `OrderStatus`, `ConcreteError` (concrete); `get_customer` (customers); `lock_account`, `balance`, `post_entry`, `EntryKind` (accounts); `record_event`; `now_utc`; `to_str`.
- Produces:
  - Table `override(id, order_id uuid not null, customer_id uuid not null, approved_by uuid, approved_by_name varchar(120), reason varchar(500), balance_at_grant numeric(14,2), created_at, used_at null, debt_after numeric(14,2) null)`; partial unique index `(order_id) where used_at is null`. (No FK to `concrete_order`: cashdesk never reads concrete's tables; the id comes from `lock_order`.)
  - `payment_preview(db, order_id, actor) -> PaymentPreview` — `{order_id, number, customer_id, customer_name, total_ttc, balance, credit_limit, balance_after, within_limit: bool, override: OverrideOut | None}`; read-only, no locks.
  - `grant_override(db, order_id, *, reason: str, actor) -> Override` — `lock_order`; sale + `awaiting_confirmation` (409 `order_not_awaiting_confirmation`, 422 `not_sale`); existing unused → 409 `override_exists`; audit `override.granted` `{"number", "customer_id", "total_ttc", "balance", "credit_limit", "reason"}`.
  - `confirm_payment(db, order_id, actor) -> ConfirmationResult` — exact order: `lock_order` → status/kind checks → customer active (422 `customer_inactive`) → `lock_account` → `b = balance()` → `after = b − total_ttc` → open Override for the Order (`with_for_update`) → if `after < −credit_limit` and no Override → `CashdeskError("credit_limit_exceeded")` (409) → `post_entry(kind=ORDER_CHARGE, amount=−total_ttc, label=number, ref_type="order", ref_id=order.id, actor)` → `mark_confirmed` → if Override: set `used_at`, `debt_after = max(0, −after)`, audit `override.used` `{"number", "debt_after", "needed": after < −credit_limit}`. Returns `{order: OrderOut-compatible fields, balance_after, override_used: bool}`.
  - Routes (cashdesk router):
    - `GET /api/orders/{order_id}/payment` (`CASHIER, MANAGER`) → `PaymentPreviewOut`.
    - `POST /api/orders/{order_id}/confirm-payment` (`CASHIER`) → 200 `ConfirmationOut{order_id, number, status, total_ttc, balance_after, override_used}`.
    - `POST /api/orders/{order_id}/override` (`MANAGER`) `{reason 3–500 SAFE_TEXT}` → 201 `OverrideOut{id, order_id, approved_by_name, reason, created_at, used_at, debt_after}`.
  - Errors: as above, plus concrete's 404 `order_not_found` / 403 `plant_forbidden` surfaced unchanged; 409 `order_not_awaiting_confirmation` for internal or already confirmed Orders.

- [ ] **Step 1: Write the failing tests** (reuse `tests/concrete/helpers.py`; an order with `total_ttc` T made via the API)

```python
def test_confirm_within_limit_charges_account(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)              # total_ttc "23324.00" (collected, 2 m³, no pump)
    deposit(cashier_client, customer, amount="20000.00"); customer.credit_limit = Decimal("3324.00"); db.flush()
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["balance_after"], r.json()["status"]) == (200, "-3324.00", "open")   # exactly −limit: allowed
    e = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"][0]
    assert (e["kind"], e["amount"], e["label"]) == ("order_charge", "-23324.00", o["number"])

def test_one_cent_over_limit_is_refused_and_posts_nothing(...): ...
    # credit_limit 3323.99 → 409 credit_limit_exceeded; account balance still 20000.00; order still awaiting_confirmation

def test_override_lets_it_pass_once(manager_client, cashier_client, ...): ...
    # manager POST override {reason:"Client fidèle"} → 201; second → 409 override_exists
    # (credit_limit 3323.99) confirm → 200 override_used true; override debt_after "3324.00"
    # audit has override.granted then override.used {"needed": true}

def test_preview(cashier_client, ...): ...   # credit_limit 3323.99: within_limit false, balance_after "-3324.00", override None

def test_double_confirmation_refused(cashier_client, ...): ...   # second → 409 order_not_awaiting_confirmation; one order_charge only

def test_internal_order_cannot_be_paid(cashier_client, ...): ...   # 409 order_not_awaiting_confirmation

def test_cashier_of_other_plant_forbidden(db, ...): ...   # P2 cashier → 403 plant_forbidden

def test_agent_cannot_confirm(agent_client, ...): ...   # 403 forbidden_role

def test_concurrent_confirmations_respect_limit(engine): ...
    # two real connections (not the rolled-back `db` fixture; clean up rows after): customer limit fits one of two orders.
    # Thread A: confirm_payment(order1) holds its transaction open after post; thread B: confirm_payment(order2) blocks on
    # lock_account; A commits → B reads the new balance → raises credit_limit_exceeded.
```

- [ ] **Step 2: Run** `uv run pytest tests/cashdesk/test_payment_confirmation.py -v` → FAIL
- [ ] **Step 3: Implement** model, migration, `confirmations.py`, schemas, routes; update the lock-order comment in `deposits.py` and `accounts.lock_account` docstring to include the order row.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(cashdesk): payment confirmation within credit limit, manager overrides"`

---

### Task 6: Web — admin catalogue and Price Lists

**Files:**
- Create: `src/admin/{CataloguePage, PriceListsPage}.tsx` + `.test.tsx` each
- Modify: `src/App.tsx`, `src/layout/nav.ts` (+ `AppShell.test.tsx`), `src/i18n/fr.json`, `src/test/server.ts`, `src/admin/AuditPage.tsx` (labels for the new audit actions); regenerate `packages/contracts`
- Modify: `apps/api/tests/test_openapi_export.py` (assert `/api/products`, `/api/plants/{plant_id}/price-lists`, `/api/orders`, `/api/orders/{order_id}/confirm-payment` in paths)

**Interfaces:**
- Consumes: Task 1–2 endpoints; `parseDecimalInput`, `looksLikeGroupedThousands`, `formatDzd`, `formatDateTime`, `todayAlgiers`.
- Produces:
  - Routes `/admin/catalogue`, `/admin/price-lists` (admin). Admin menu adds *Catalogue* and *Tarifs* before *Plafonds*.
  - **CataloguePage:** two tabs *Produits* (*Code, Désignation, Actif*) and *Adjuvants* (*Nom, Dosage, Actif*); create modal; inline active switch.
  - **PriceListsPage:** Plant `Select`; current list card (*En vigueur depuis*) and history table; *Nouveau tarif* opens a form pre-filled from the current list (or empty): *Date d'effet* (min today), *Transport (DZD/km)*, *Pompe (DZD/m³)*, *Déplacement pompe (DZD/km)*, one amount per active Product and Admixture (blank = not sold). Every amount uses the ambiguous-amount rule (`"150.000"` refused, nothing sent).
  - i18n: `catalogue.*`, `priceLists.*`, `errors.*` for every new API code of Tasks 1–5, `audit.actions.*` for the new actions.

- [ ] **Step 1: Write the failing tests**

```tsx
it("admin creates a product", async () => { /* code "b25", name → MSW POST receives {code:"b25", name:"Béton B25"}; row "B25" appears */ });
it("new price list is pre-filled from the current one", async () => { /* current B25 9000.00 → form field B25 shows 9000,00 */ });
it("blank product price is omitted from the POST", async () => { /* products array excludes it */ });
it("price '150.000' is refused as ambiguous and not sent", async () => {});
it("backdated list shows French error", async () => { /* 422 valid_from_in_past → t("errors.valid_from_in_past") */ });
it("admin menu shows Catalogue and Tarifs; agent's does not", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/admin src/layout` → FAIL
- [ ] **Step 3: Implement** `pnpm gen:contracts`, pages, routes, nav, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck && cd apps/api && uv run pytest tests/test_openapi_export.py` → PASS; second `pnpm gen:contracts` leaves `git diff --exit-code packages/contracts` clean.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): admin catalogue and per-plant price lists"`

---

### Task 7: Web — Orders for agents and managers

**Files:**
- Create: `src/orders/{OrdersPage, OrderForm, OrderPage, QuoteCard}.tsx`, `src/orders/queries.ts` + `OrdersPage.test.tsx`, `OrderForm.test.tsx`, `OrderPage.test.tsx`
- Modify: `src/App.tsx`, `src/layout/nav.ts`, `src/i18n/fr.json`, `src/test/server.ts`

**Interfaces:**
- Consumes: Task 3–5 endpoints; `CustomerPicker`, `useAuth().user.plants`, `formatDzd`, `formatDateTime`, `parseDecimalInput`.
- Produces:
  - Routes: `/orders`, `/orders/:id` (`commercial_agent, cashier, manager, admin`), `/orders/new` (`commercial_agent, manager, admin`). Menu: agent → *Commandes*, *Nouvelle commande*, *Clients*; manager adds *Commandes*; admin adds both.
  - `queries.ts`: `ORDERS_KEY`, `useOrders(filters)`, `useOrder(id)`, `useQuote(body)` (debounced 300 ms, only when the form is complete), mutations that invalidate `ORDERS_KEY` and the Customer account key.
  - **OrderForm:** *Site* (`Select` of the user's Plants; preselected when one), *Type* (`SegmentedControl` *Vente* / *Interne*), *Client* (CustomerPicker) or *Bénéficiaire*, *Destination*, *Produit* and *Adjuvant* (options from `/price-list/current` of the chosen Plant, with their price), *Enlèvement client* switch, *Pompe* switch, *Distance (km)* (hidden when collected and no Pump), *Quantité (m³)* (2 decimals, `"1.005"`/`"10,500"` refused as ambiguous), *Remise (%)* with the user's ceiling shown as a hint; **QuoteCard** shows *Prix unitaire HT*, *Déplacement pompe*, *Total HT*, *TVA 19 %*, *Total TTC* from the `/quote` response (never computed in the browser). On 201 navigate to `/orders/<id>`.
  - **OrdersPage:** filters *Statut* and *Site*, search by number; table (*N°, Date, Site, Client / Bénéficiaire, Produit, Quantité, Total TTC, Statut*).
  - **OrderPage:** details, price breakdown, status badge; actions by role and status: *Annuler* (agent, manager; awaiting confirmation; reason modal), *Modifier la remise* (manager; sale awaiting), *Approuver* (manager; internal awaiting), *Accorder une dérogation* (manager; sale awaiting; reason modal; shows the Payment preview's `balance_after` and limit), and for a cashier the `PaymentPanel` from Task 8.
  - i18n: `orders.*`, `orderStatus.<status>` (*En attente de confirmation, Ouverte, En cours, Terminée, Clôturée*), `orderKinds.*`.

- [ ] **Step 1: Write the failing tests**

```tsx
it("quote card shows the API totals", async () => { /* MSW /quote → total_ttc "142612.58" → formatDzd("142612.58") visible */ });
it("km field hides for collected without pump", async () => {});
it("product options come from the plant's current price list", async () => { /* "B25 — 9 000,00 DZD" option */ });
it("discount above ceiling shows French error", async () => { /* POST 403 discount_above_ceiling */ });
it("internal order asks for a recipient, not a customer", async () => {});
it("agent sees Annuler but not Approuver on an awaiting internal order; manager sees both", async () => {});
it("cancel posts the reason", async () => { /* MSW receives {reason:"Client a annulé"} */ });
```

- [ ] **Step 2: Run** `pnpm --filter web test src/orders` → FAIL
- [ ] **Step 3: Implement** pages, queries, routes, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(web): order taking with live quote, order list and details, manager actions"`

---

### Task 8: Web — Cashier Payment Confirmation

**Files:**
- Create: `src/cash/{ConfirmationsPage, PaymentPanel}.tsx` + `.test.tsx` each
- Modify: `src/App.tsx`, `src/layout/nav.ts`, `src/orders/OrderPage.tsx`, `src/i18n/fr.json`, `src/test/server.ts`

**Interfaces:**
- Consumes: Task 5 endpoints, `useOrders`, `ORDERS_KEY`.
- Produces:
  - Route `/cash/orders` (`cashier, manager, admin`); cashier menu adds *Commandes à confirmer* after *Caisse*.
  - **ConfirmationsPage:** sale Orders `status=awaiting_confirmation` of the user's Plants, oldest first (*N°, Date, Site, Client, Total TTC*), row → `/orders/<id>`.
  - **PaymentPanel** (on OrderPage, cashier/admin, sale awaiting): from `GET /payment` shows *Total TTC*, *Solde actuel*, *Limite de crédit*, *Solde après*; *Solde après* red when `!within_limit`. Within limit or with an Override (shows "Dérogation accordée par <name> : <reason>") → *Confirmer le paiement* opens a confirm modal, then POST; on success shows "Paiement confirmé" and the order turns *Ouverte*. Over limit without Override → button disabled, message "Limite de crédit dépassée : un versement ou une dérogation du manager est nécessaire", link *Nouveau versement* to `/cash/deposits/new?customer=<id>` (DepositPage pre-selects the Customer from the query string).
  - On 409 `credit_limit_exceeded` (balance changed meanwhile) the panel refetches the preview and shows the French error.

- [ ] **Step 1: Write the failing tests**

```tsx
it("within limit: confirm asks, posts once, shows Ouverte", async () => {});
it("over limit without override: button disabled and deposit link carries the customer", async () => {});
it("override shown and confirmation allowed", async () => {});
it("409 credit_limit_exceeded refetches the preview", async () => { /* preview GET called twice */ });
it("confirmations list shows only awaiting sale orders", async () => { /* MSW asserts ?status=awaiting_confirmation */ });
it("deposit page preselects customer from ?customer=", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/cash src/orders` → FAIL
- [ ] **Step 3: Implement** pages, panel, DepositPage query-string preselect, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS. Then in the dev app: as admin create B25 and a Price List for P1; as agent take an Order; as cashier record a Deposit and confirm payment; check the Customer statement shows the `order_charge` with the CMD number.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): cashier payment confirmation with credit check and overrides"`

---

### Task 9: Docs and end-to-end check

**Files:**
- Create: `infrastructure/docker/walk-plan3.sh` (asserting, like `walk-plan2.sh`; every step checks status and key fields, exits non-zero on the first mismatch, prints `WALK OK`)
- Modify: `docs/architecture/overview.md` (§5: `concrete_order` gains `number`, `internal_recipient`, the copied price columns, `total_ht`, `vat`, `cancel_reason`; `price_list` gains `created_by`; `override` gains `customer_id`, `balance_at_grant`, `used_at`; §6: rounding rule and Override at Payment Confirmation; §7: lock order), `GLOSSARY.md` (Override: "…letting a Payment Confirmation take a Customer beyond their Credit Limit"), `README.md` (new pages per role)

- [ ] **Step 1: Rebuild prod stack** `docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build && sh infrastructure/docker/smoke.sh` → passes.
- [ ] **Step 2: Write and run `walk-plan3.sh`:** admin creates Plant P1, B25, a Price List for today (B25 9000.00, transport 50.00, pump 1500.00 + 100.00/km), an agent (P1, discount ceiling 5), a manager and a cashier (P1); agent creates a Customer (limit 0) and an Order (collected, 2 m³) → `CMD-P1-<year>-000001`, `total_ttc 21420.00`; discount 5.01 → 403 `discount_above_ceiling`; cashier confirms → 409 `credit_limit_exceeded`; manager grants an Override → cashier confirms → 200, `balance_after -21420.00`; second confirm → 409; `audit-verify` → chain intact. Prints `WALK OK`.
- [ ] **Step 3: Update docs** as listed.
- [ ] **Step 4: Run** `pnpm test:api && pnpm --filter web test && pnpm --filter web typecheck` → all PASS.
- [ ] **Step 5: Commit** — `git commit -m "docs: plan 3 data model, rounding, overrides; walk script"`

---

## Done when

- All suites and typecheck pass; `test_architecture.py` shows no cross-module internal imports; `test_app_role.py` passes with every new table granted; `walk-plan3.sh` prints `WALK OK` on the prod-like stack.
- Next: write Plan 4 (Withdrawals & gate). It will use `lock_order` and the Order's `quantity_m3`/status, `next_number("BL", plant_code=…)`, add quantity increase (a second Payment Confirmation for the delta) and early close (`order_credit` for the unwithdrawn value).
