# Walk-in Customer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a Commercial Agent take a sale Order on a plain name (+ optional phone) by auto-creating an *occasional* Customer, and suggest promoting returning walk-ins to regular Customers.

**Architecture:** `customer.occasional` flag in the customers module; `customers.find_or_create_walk_in()` is the only way to create one. `create_order` calls it inside its transaction when the body carries `walk_in` instead of `customer_id`. Ledger, Payment Confirmation and refunds are untouched (credit limit stays 0, so payment in full is already enforced).

**Tech Stack:** FastAPI + SQLAlchemy + Alembic + pytest (apps/api); React + Mantine + TanStack Query + MSW/vitest (apps/web); contracts generated from OpenAPI (`pnpm gen:contracts`).

**Spec:** `docs/superpowers/specs/2026-11-23-walk-in-customer-design.md`

## Global Constraints

- Occasional Customers always have `credit_limit = 0`; raising it is refused while `occasional` is true.
- Recurrence matches on the **normalised phone only** (`_normalise_phone`); no phone → no match, a new record each time.
- The returning suggestion appears from the occasional Customer's **2nd sale Order**.
- The occasional Customer is created in the same transaction as the Order: a refused Order leaves no Customer row (and no number gap).
- Customer list and CustomerPicker exclude occasional Customers by default.
- Promotion keeps the same Customer id and ledger; it only sets `occasional = false` (plus any field edits).
- UI copy (fr): "Client de passage", "Paiement intégral à la caisse", "Ce client revient — l'enregistrer ?", "Enregistrer comme client habituel", filter "Occasionnels", badge "passage".
- Work on a new branch `walk-in-customer` from `main` (current branch is already merged). Commit the spec with Task 1.

## Review Focus

1. Walk-in phone equals an **active regular** Customer's phone → 409 `walk_in_phone_is_customer`; the form offers to pick that Customer instead. (Task 1 + Task 3 tests)
2. Order refused after the walk-in was resolved (e.g. discount above ceiling, no price list) → no occasional Customer persisted. (Task 2 test)
3. Body with both `customer_id` and `walk_in`, or `walk_in` on an Internal Order → 422 `walk_in_conflict` / `walk_in_not_allowed`. (Task 2 test)
4. Phone typed with spaces/dots (`0555 12.34.56`) matches the stored `0555123456`. (Task 1 test)
5. Inactive occasional Customer with the matching phone → not reused; a new one is created. (Task 1 test)

---

### Task 1: Occasional Customers in the customers module

**Files:**
- Create: `apps/api/alembic/versions/0012_customer_occasional.py` (revision `"0012"`, down `"0011"`: add `occasional boolean not null server_default false`; index `ix_customer_occasional_phone` on `(phone) where occasional`)
- Modify: `apps/api/src/oualimp/modules/customers/models.py` (column), `schemas.py`, `service.py`, `api.py`, `__init__.py`
- Modify: `GLOSSARY.md` (add **Walk-in Customer** under Customers: "A Customer recorded from just a name and optional phone when an Order is taken, flagged occasional; pays in full before Payment Confirmation. _Avoid_: client de passage (in code), DIVERS")
- Add: `docs/superpowers/specs/2026-11-23-walk-in-customer-design.md` (already written)
- Test: `apps/api/tests/customers/test_walk_in.py`

**Interfaces:**
- Produces:
  - `Customer.occasional: Mapped[bool]` (default False); `CustomerOut.occasional: bool`
  - `class WalkInIn(BaseModel): kind: CustomerKind; name: Name = None; company_name: CompanyName = None; phone: Phone = None` in `customers/schemas.py`, exported
  - `find_or_create_walk_in(db: Session, data: WalkInIn, actor: CurrentUser) -> Customer` in `service.py`, exported. Reuse = most recently created **active** occasional Customer with the same normalised phone (stored name kept, not overwritten). Phone held by an active non-occasional Customer → `CustomerError("walk_in_phone_is_customer")` (409). New record audited as `customer.created` with `"occasional": True` in data.
  - `search_customers(db, q, *, include_inactive: bool, limit: int, occasional: Literal["exclude", "include", "only"] = "exclude")`; GET `/api/customers` gains query param `occasional` (same literal, default `"exclude"`).
  - `CustomerPatch.occasional: Literal[False] | None = None` — only promotion; audited as `customer.promoted`.
  - `set_credit_limit` raises `CustomerError("occasional_credit_forbidden")` (403) when `customer.occasional` and amount > 0.

- [ ] **Step 1: Create branch** `git switch main && git pull && git switch -c walk-in-customer` (carry the spec file over).
- [ ] **Step 2: Write failing tests** in `test_walk_in.py`:
  - `test_walk_in_created_occasional_with_zero_credit`: `find_or_create_walk_in(db, WalkInIn(kind="individual", name="Karim", phone="0555123456"), actor)` → `occasional is True`, `credit_limit == Decimal("0.00")`, an AuditEvent `customer.created` with `data["occasional"] is True`.
  - `test_walk_in_reused_by_normalised_phone`: second call with `phone="0555 12.34.56"`, `name="K. Autre"` returns the same id; name stays `"Karim"`.
  - `test_walk_in_without_phone_always_new`: two calls without phone → two ids.
  - `test_walk_in_inactive_not_reused`: deactivate the first → second call returns a new id.
  - `test_walk_in_phone_of_regular_customer_refused`: regular Customer with phone `0555123456` → raises code `walk_in_phone_is_customer`.
  - `test_search_excludes_occasional_by_default`: GET `/api/customers?q=Karim` → `[]`; `?q=Karim&occasional=include` → 1; `?occasional=only` lists only occasional ones.
  - `test_credit_limit_refused_while_occasional`: PUT credit-limit `"1000.00"` → 403 `occasional_credit_forbidden`; `"0.00"` → 200.
  - `test_promote_keeps_id_and_audits`: PATCH `{"occasional": false, "nif": "<valid 15 digits>"}` → 200, same id, `occasional` false, AuditEvent `customer.promoted`; PATCH `{"occasional": true}` → 422.
- [ ] **Step 3: Run** `cd apps/api && uv run pytest tests/customers/test_walk_in.py -v` → FAIL (import errors).
- [ ] **Step 4: Implement** model column, migration, schemas, service functions, API param and exports as in Interfaces. Add the new codes to `CustomerError.STATUS` (`walk_in_phone_is_customer: 409`, `occasional_credit_forbidden: 403`). Add **Walk-in Customer** to GLOSSARY.md.
- [ ] **Step 5: Run** `cd apps/api && uv run pytest tests/customers -v` → all PASS (existing tests unchanged).
- [ ] **Step 6: Commit** `feat(api): occasional (walk-in) customers`.

### Task 2: Orders taken on a walk-in

**Files:**
- Modify: `apps/api/src/oualimp/modules/concrete/schemas.py` (`OrderIn`, `OrderOut`), `orders.py` (`create_order`), `api_orders.py` (`order_out`), `errors.py`
- Modify: `apps/api/src/oualimp/modules/cashdesk/confirmations.py`, `cashdesk/schemas.py`, `cashdesk/api.py` (add `customer_occasional: bool` beside `customer_name`)
- Modify: `apps/api/tests/concrete/helpers.py` (`order_body` accepts `customer=None` + `walk_in=` kw already via `**kw`)
- Test: `apps/api/tests/concrete/test_walk_in_orders.py`
- Regenerate: `packages/contracts/openapi.json`, `packages/contracts/src/schema.d.ts`

**Interfaces:**
- Consumes: `WalkInIn`, `find_or_create_walk_in` from Task 1.
- Produces:
  - `OrderIn.walk_in: WalkInIn | None = None`
  - `OrderOut.customer_occasional: bool` and `OrderOut.customer_returning: bool` (true when the Customer is occasional and has ≥ 2 sale Orders; count query only when `occasional`, so regular lists cost nothing extra)
  - Cash desk confirmation items carry `customer_occasional: bool`.
  - New `ConcreteError` codes: `walk_in_conflict` (422, both `customer_id` and `walk_in`), `walk_in_not_allowed` (422, `walk_in` on an Internal Order).

- [ ] **Step 1: Write failing tests** in `test_walk_in_orders.py` (use `priced_plant`, `order_body(plant, b25, None, walk_in={...})`):
  - `test_sale_on_walk_in_creates_occasional_customer`: POST 201; `customer_name == "Karim"`, `customer_occasional is True`, `customer_returning is False`; `GET /api/customers/{id}/account` balance `"0.00"`.
  - `test_second_order_same_phone_is_returning`: two POSTs with phone `0555123456` → same `customer_id`, second has `customer_returning is True`.
  - `test_walk_in_and_customer_id_conflict`: 422 `walk_in_conflict`.
  - `test_walk_in_on_internal_order_refused`: 422 `walk_in_not_allowed`.
  - `test_refused_walk_in_order_leaves_no_customer`: with `set_discount_ceiling` at 5 and `discount_pct="10.00"` → 403, and `db.scalar(select(func.count()).select_from(Customer).where(Customer.occasional))` is 0.
  - `test_walk_in_phone_of_regular_customer_returns_409`: 409 `walk_in_phone_is_customer`.
  - `test_walk_in_order_confirmed_in_full`: confirm via the cash desk with full payment (reuse the existing confirmation helper `confirmed_order` pattern) → status `open`, confirmation item shows `customer_occasional is True`; partial payment refused with the existing credit-limit error code.
- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/concrete/test_walk_in_orders.py -v` → FAIL.
- [ ] **Step 3: Implement.** In `create_order`, resolve the sale party as: `customer_id` → existing path; `walk_in` → `find_or_create_walk_in(db, data.walk_in, actor)` **after** all other validation (`_km`, pump, `_check_discount`, `_price`) and before `next_number`, so a refusal rolls back with the caller's transaction and never creates the row first. Neither → `customer_required` as today. The conflict/not-allowed checks go first.
- [ ] **Step 4: Run** `cd apps/api && uv run pytest -q` → all PASS.
- [ ] **Step 5: Regenerate contracts** `pnpm gen:contracts`; `cd apps/web && pnpm typecheck` → passes.
- [ ] **Step 6: Commit** `feat(api): sale orders on a walk-in customer`.

### Task 3: Order form — "Client de passage"

**Files:**
- Create: `apps/web/src/orders/WalkInFields.tsx`
- Modify: `apps/web/src/orders/OrderForm.tsx`, `apps/web/src/customers/queries.ts`, `apps/web/src/i18n/fr.json`
- Test: `apps/web/src/orders/OrderForm.test.tsx`

**Interfaces:**
- Consumes: `OrderIn.walk_in`, `CustomerOut.occasional`, GET `/api/customers?occasional=include` (Tasks 1–2).
- Produces:
  - `useCustomerSearch(q, { includeInactive?, occasional?: "exclude" | "include" | "only", enabled? })` (default `"exclude"`, part of the query key).
  - `WalkIn = { kind: "individual" | "business"; name: string; phone: string }`
  - `<WalkInFields value: WalkIn; onChange(v: WalkIn); onPickCustomer(c: Customer) />` — kind SegmentedControl (Personne / Entreprise), name TextInput (label "Nom" or "Raison sociale" by kind), phone TextInput. When the phone has ≥ 9 digits, searches with `occasional: "include"` (debounced 250 ms): a regular match shows an Alert "Ce numéro appartient à {name}" with a button "Choisir ce client" → `onPickCustomer`; an occasional match shows "Ce client revient — l'enregistrer ?" (info only; promotion happens from the Order or Customer page).
- OrderForm: under the CustomerPicker an `Anchor` "Client de passage" toggles `walkInMode`; in walk-in mode an Anchor "Client enregistré" toggles back. Body sends `walk_in: { kind, name|company_name, phone: phone || null }` and `customer_id: null`; body is valid when the name is non-empty. In walk-in mode the right column shows a Card "Paiement intégral à la caisse" instead of `CustomerAccountSummary`. On a 409 `walk_in_phone_is_customer`, `errorMessage` shows the fr text.
- i18n keys under `orders.walkIn.*`: `toggle`, `back`, `kindIndividual`, `kindBusiness`, `name`, `companyName`, `phone`, `payInFull`, `phoneIsCustomer`, `pickCustomer`, `returning`; error key `walk_in_phone_is_customer`.

- [ ] **Step 1: Write failing tests** in `OrderForm.test.tsx`:
  - `walk-in mode sends walk_in and no customer_id`: click "Client de passage", fill Nom "Karim", phone "0555 12 34 56", product, quantity, destination, km; submit → created body has `walk_in: { kind: "individual", name: "Karim", phone: "0555 12 34 56" }` (no `company_name` key; the API normalises the phone) and `customer_id: null`; "Paiement intégral à la caisse" visible.
  - `business walk-in sends company_name`.
  - `regular customer phone match offers to pick it`: MSW `/api/customers` with `occasional=include` returns a regular customer → alert visible; click "Choisir ce client" → back in picker mode with that customer selected.
  - `returning walk-in phone shows the suggestion`.
- [ ] **Step 2: Run** `cd apps/web && pnpm vitest run src/orders/OrderForm.test.tsx` → FAIL.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** `cd apps/web && pnpm vitest run && pnpm typecheck` → PASS.
- [ ] **Step 5: Commit** `feat(web): take an order on a walk-in customer`.

### Task 4: Promotion, lists and cash-desk badge

**Files:**
- Modify: `apps/web/src/orders/OrderPage.tsx`, `apps/web/src/customers/CustomerPage.tsx`, `apps/web/src/customers/CustomersPage.tsx`, `apps/web/src/cash/ConfirmationsPage.tsx`, `apps/web/src/i18n/fr.json`
- Test: `OrderPage.test.tsx`, `CustomerPage.test.tsx`, `CustomersPage.test.tsx`, `apps/web/src/cash/ConfirmationsPage.test.tsx`

**Interfaces:**
- Consumes: `OrderOut.customer_returning`, `OrderOut.customer_occasional`, `CustomerOut.occasional`, PATCH `{ occasional: false }`, `useCustomerSearch(..., { occasional })`, confirmation item `customer_occasional`.
- Produces: i18n `customers.occasional.*`: `badge` ("passage"), `filter` ("Occasionnels"), `promote` ("Enregistrer comme client habituel"), `returning` ("Ce client revient — l'enregistrer ?").

- [ ] **Step 1: Write failing tests:**
  - OrderPage: `customer_returning: true` → Alert with link to `/customers/{id}`; `false` → no alert. `customer_occasional: true` → "passage" badge next to the name.
  - CustomerPage: occasional customer shows badge + "Enregistrer comme client habituel"; click sends PATCH `{ occasional: false }` and the badge disappears; credit-limit form hidden while occasional.
  - CustomersPage: "Occasionnels" switch makes the search request with `occasional=only`.
  - ConfirmationsPage: row with `customer_occasional: true` shows the "passage" badge.
- [ ] **Step 2: Run** `cd apps/web && pnpm vitest run src/orders/OrderPage.test.tsx src/customers src/cash/ConfirmationsPage.test.tsx` → FAIL.
- [ ] **Step 3: Implement** per Interfaces (Mantine `Badge` variant light, color gray; promote button only for occasional customers).
- [ ] **Step 4: Run** `cd apps/web && pnpm vitest run && pnpm typecheck` and `cd apps/api && uv run pytest -q` → all PASS.
- [ ] **Step 5: Commit** `feat(web): promote returning walk-ins, occasional filter and badges`.
