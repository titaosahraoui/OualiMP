# Plan 2 — Customers & Cash Desk Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Staff create and find Customers; Commercial Agents and Managers set Credit Limits within their role ceiling; the Cashier records Deposits (5 methods) that credit the Customer Account ledger, prints a numbered Receipt, cancels a mistaken Deposit with a reversal, and closes the cash desk at the end of the day.

**Architecture:** Four new backend modules on top of Plan 1 — `numbering` (gapless document numbers), `customers` (Customers, Credit Limits), `accounts` (append-only ledger, ADR 0002) and `cashdesk` (Deposits, Receipts, Cash Closing) — each importing the others only through their package. Before the first money table exists, the application stops connecting as the database owner (ADR 0003 follow-up). The web app gets a role-based menu and Customer, cash desk, Receipt (A5 print) and Cash Closing pages.

**Tech Stack:** unchanged from Plan 1 (FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16; React, Mantine, TanStack Query, i18next, MSW). New: `tzdata` (Python dependency, so `zoneinfo("Africa/Algiers")` works on Windows).

**Spec:** `docs/architecture/overview.md` (§4 modules, §5 data model, §6 Money, §7, §8 row 2) + `GLOSSARY.md` (Customers and money) + `docs/adr/0002-customer-account-ledger.md` + `docs/adr/0003-audit-trail-tamper-evidence.md` (Consequences: non-owner role before money events).

## Global Constraints

Plan 1's Global Constraints still apply (`/api` prefix, `{"detail": "<code>"}` errors, French only in `fr.json`, UUIDv4 keys, `timestamptz` UTC, `numeric(14,2)` money, module imports only via `oualimp.modules.<name>`, lock files committed). In addition:

- Money in and out of the API is a decimal string with 2 places (`"150000.00"`); never a float. Max amount `999999999999.99` (`MAX_CREDIT_LIMIT` in identity schemas — reuse the value, define `MAX_AMOUNT` once in `oualimp.money`).
- Ledger sign convention (ADR 0002): `balance(customer) = Σ amount`; `deposit > 0`, `order_charge < 0`; Debt = `max(0, −balance)`.
- Account entries and audit events are never updated or deleted; corrections are reversing entries.
- "Day" for Receipts, Cash Closing and numbering years is the calendar day in `Africa/Algiers`, computed in Python with `zoneinfo`; stored timestamps stay UTC.
- Document numbers: `RC-YYYY-NNNNNN` (company-wide, yearly, gapless). A number is never reused, even when its Deposit is cancelled.
- Deposit methods (exact values): `cash`, `cheque`, `transfer`, `card`, `bank_deposit`. French labels: Espèces, Chèque, Virement, Carte bancaire, Versement bancaire.
- Audit actions added: `customer.created`, `customer.updated`, `customer.credit_limit_changed`, `deposit.cancelled`, `cash_closing.created` (money as strings, ADR 0003 writer rules).
- Role access (Admin always passes `require_roles`):

  | Capability | commercial_agent | cashier | manager | gate_guard |
  |---|---|---|---|---|
  | Search / view / create / edit Customer, view account | ✓ | ✓ | ✓ | — |
  | Activate / deactivate Customer | — | — | ✓ | — |
  | Set Credit Limit (≤ own `role_ceiling.credit_limit_max`) | ✓ | — | ✓ | — |
  | Record Deposit, print Receipt, Cash Closing | — | ✓ | — | — |
  | Cancel Deposit | own, same day, desk not closed | | any | — |
  | List all Deposits / Cash Closings | own only | | ✓ | — |

## Decisions this plan makes (not fixed by the spec — review before executing)

1. **No Plant on Deposits or Customers.** Customers are company-wide (glossary); the Cashier collects for all product lines, so Deposits and Cash Closings are per Cashier, not per Plant. Plant access checks start in Plan 3 (Orders).
2. **Customer fields:** `individual` needs `name`; `business` needs `company_name` (`name` = optional contact). NIF optional, 15–20 digits, unique when present. Phone optional, `+` and 9–15 digits after removing spaces, dots and dashes. No customer number (the legacy number question belongs to the Plan 5 import).
3. **Credit Limit:** any value ≤ the setter's ceiling is allowed, including lowering a limit someone above them set. A new ceiling never changes existing limits. Lowering a limit below the current Debt is allowed (it only blocks future charges, Plan 3).
4. **Deposit details:** `reference` (cheque / transfer / slip number) required for `cheque`, `transfer`, `bank_deposit`; `bank` required for `cheque` and `bank_deposit`. Deposits to an inactive Customer are refused.
5. **Cash Closing is final** for that Cashier and day: afterwards the Cashier can record no Deposit and cancel none for that day (a Manager still can cancel). A forgotten past day can be closed later. A non-zero difference needs a note.
6. **Receipt** is an HTML page printed by the browser on A5 (`@page { size: A5 }`), showing company name from `OUALIMP_COMPANY_NAME`; amount in figures only (amount in words left out; easy to add).

## Review Focus

1. **Midnight in Algiers.** A Deposit at 23:30 UTC on 31 Dec belongs to 1 Jan in Algiers (UTC+1): its number is `RC-<next year>-000001` and it counts in the next day's Cash Closing, not the previous one. (Tasks 2, 6)
2. **Gapless numbers under failure.** A Deposit request that fails after taking a number (e.g. `bank_required` raised late, or any rollback) leaves no hole: the next Deposit gets the same number. Two Deposits in a row get consecutive numbers. (Tasks 2, 5)
3. **Cash Closing counts only live cash.** Expected cash = non-cancelled `cash` Deposits of that Cashier that Algiers day; cheques, cards, cancelled Deposits and other Cashiers' Deposits are excluded. (Task 6)
4. **Credit Limit boundaries.** Exactly the ceiling is accepted, one cent above is 403 `credit_limit_above_ceiling`; a Cashier gets 403 `forbidden_role`; an Admin (NULL ceiling) can set any value up to `MAX_AMOUNT`. (Task 3)
5. **Amounts people type.** `0`, negatives, 3 decimals, values over `MAX_AMOUNT` → 422 `invalid_request` from the API; in the web form `"150.000"` is refused as ambiguous (reuse `parseDecimalInput` / `looksLikeGroupedThousands`), never sent as 150. (Tasks 5, 8)

---

## File Structure

```
apps/api/
  alembic/versions/0006_app_role.py, 0007_numbering.py, 0008_customers.py, 0009_accounts.py, 0010_cashdesk.py
  src/oualimp/
    money.py                         # MAX_AMOUNT, Money (pydantic type), to_str(Decimal) -> "0.00"
    clock.py                         # ALGIERS, now_utc(), algiers_day(dt) -> date, day_bounds_utc(date)
    cli.py                           # + set-app-db-password
    config.py                        # + company_name, migration_database_url, app role settings
    main.py, all_models.py           # mount/import new modules
    modules/numbering/  __init__.py, models.py, service.py
    modules/customers/  __init__.py, models.py, service.py, schemas.py, api.py
    modules/accounts/   __init__.py, models.py, service.py, schemas.py, api.py
    modules/cashdesk/   __init__.py, models.py, deposits.py, closings.py, schemas.py, api.py
  tests/
    test_app_role.py, test_clock.py, test_routes_require_login.py
    numbering/test_numbering.py
    customers/test_customers_api.py, test_credit_limit.py
    accounts/test_ledger.py, test_account_api.py
    cashdesk/test_deposits_api.py, test_cancel_deposit.py, test_cash_closing.py
apps/web/src/
  layout/AppShell.tsx (+ nav.ts)     # role-based menu
  customers/ CustomersPage.tsx, CustomerForm.tsx, CustomerPage.tsx, CreditLimitForm.tsx, CustomerPicker.tsx (+ tests)
  cash/ DepositPage.tsx, DepositsPage.tsx, ReceiptPage.tsx, ClosingPage.tsx, ClosingsPage.tsx (+ tests)
  format.ts                          # + formatDateTime, formatDay (Africa/Algiers)
infrastructure/docker/ api-entrypoint.sh, compose.prod.yml, .env.example
docs/adr/0003-audit-trail-tamper-evidence.md   # note the limit is now narrowed
```

---

### Task 1: Application connects as a non-owner database role

ADR 0003 asks for this before money events arrive: the app role can read and write rows but cannot disable triggers, alter tables or truncate, so append-only tables stay append-only even if the app is compromised.

**Files:**
- Create: `alembic/versions/0006_app_role.py`, `tests/test_app_role.py`
- Modify: `config.py`, `alembic/env.py`, `cli.py`, `infrastructure/docker/{api-entrypoint.sh, compose.prod.yml, .env.example}`, `README.md`
- Modify: `pyproject.toml` (add `tzdata`) — needed from Task 2 on, added here with the other infra change

**Interfaces:**
- Produces:
  - DB role `oualimp_app` (`NOLOGIN` when created by the migration; `create role` inside a `DO` block guarded by `pg_roles`, since the role is cluster-wide and the test DB shares the cluster). Migration grants: `USAGE` on schema `public`; `SELECT, INSERT, UPDATE, DELETE` on all existing tables except `alembic_version`; `USAGE, SELECT` on sequences; `ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA public` with the same grants so later tables are covered; then `REVOKE UPDATE, DELETE, TRUNCATE ON audit_event FROM oualimp_app`. Downgrade revokes; it never drops the role.
  - Every later migration that creates an append-only table revokes `UPDATE, DELETE, TRUNCATE` from `oualimp_app` on it (Task 4 does so for `account_entry`).
  - `Settings.migration_database_url: str | None = None` — Alembic uses it when set, else `database_url` (dev keeps using the owner for both). Parts form: `OUALIMP_MIGRATION_DB_USER` (default `oualimp`) / `OUALIMP_MIGRATION_DB_PASSWORD`, built like `database_url`.
  - CLI `oualimp set-app-db-password` (runs with the migration URL): `ALTER ROLE oualimp_app LOGIN PASSWORD <OUALIMP_DB_PASSWORD>` (use `psycopg.sql.Literal`, never string formatting). Exit 1 with `error: OUALIMP_DB_PASSWORD is not set` when missing.
  - Prod: entrypoint runs `alembic upgrade head`, `oualimp set-app-db-password`, then uvicorn. `compose.prod.yml` api env: `OUALIMP_DB_USER=oualimp_app`, `OUALIMP_DB_PASSWORD=${APP_DB_PASSWORD}`, `OUALIMP_MIGRATION_DB_PASSWORD=${POSTGRES_PASSWORD}`. `.env.example` gains `APP_DB_PASSWORD=change-me-too`.

- [ ] **Step 1: Write the failing tests** (`tests/test_app_role.py`; the `db` fixture runs as owner, which may `SET LOCAL ROLE`)

```python
def as_app(db): db.execute(text("set local role oualimp_app"))

def test_app_role_can_read_and_write_identity_tables(db):
    as_app(db)
    db.execute(text("insert into plant(id, code, name, active) values (gen_random_uuid(), 'R1', 'x', true)"))
    assert db.execute(text("select count(*) from plant where code='R1'")).scalar() == 1

@pytest.mark.parametrize("sql", [
    "alter table audit_event disable trigger audit_event_no_update_delete",
    "truncate audit_event",
    "update audit_event set action = 'x'",
    "create table evil(id int)",
])
def test_app_role_cannot_bypass_append_only_or_change_schema(db, sql):
    as_app(db)
    with pytest.raises(ProgrammingError) as e:   # psycopg InsufficientPrivilege
        with db.begin_nested(): db.execute(text(sql))
    assert "permission denied" in str(e.value) or "must be owner" in str(e.value)

def test_every_table_is_granted_to_app_role(db):
    missing = db.execute(text("""
        select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'
        and not has_table_privilege('oualimp_app', 'public.'||tablename, 'SELECT,INSERT')""")).scalars().all()
    assert missing == []

def test_set_app_db_password_requires_password(monkeypatch, capsys):
    monkeypatch.delenv("OUALIMP_DB_PASSWORD", raising=False)
    assert main(["set-app-db-password"], session_factory=...) == 1
    assert "OUALIMP_DB_PASSWORD" in capsys.readouterr().err
```

`test_every_table_is_granted_to_app_role` stays in the suite: it fails for any later table a migration forgets.

- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/test_app_role.py -v` → FAIL (`role "oualimp_app" does not exist`)
- [ ] **Step 3: Implement** migration, settings, env.py, CLI command, infra files; `uv add tzdata`.
- [ ] **Step 4: Run** full suite → PASS. Prod stack: `docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build && sh infrastructure/docker/smoke.sh` → passes; `docker compose ... exec db psql -U oualimp -c "select usename from pg_stat_activity where datname='oualimp' and application_name<>'psql'"` shows `oualimp_app`.
- [ ] **Step 5: Commit** — `git commit -m "feat(db): application runs as non-owner role oualimp_app (ADR 0003)"`

---

### Task 2: Clock helpers and the `numbering` module

**Files:**
- Create: `src/oualimp/clock.py`, `modules/numbering/{__init__.py, models.py, service.py}`, `alembic/versions/0007_numbering.py`
- Modify: `all_models.py`
- Test: `tests/test_clock.py`, `tests/numbering/test_numbering.py`

**Interfaces:**
- Produces:
  - `oualimp.clock`: `ALGIERS = ZoneInfo("Africa/Algiers")`; `now_utc() -> datetime` (the one place code asks for "now", so `freezer` controls it); `algiers_day(at: datetime) -> date`; `day_bounds_utc(day: date) -> tuple[datetime, datetime]` (half-open `[start, end)` in UTC).
  - Table `doc_counter(series varchar(8), plant_code varchar(6) default '', year int, last_value int not null, PK(series, plant_code, year))`.
  - `oualimp.modules.numbering.next_number(db, series: str, *, at: datetime, plant_code: str = "") -> str`. Year = `algiers_day(at).year`. One statement: `insert … values (…, 1) on conflict (series, plant_code, year) do update set last_value = doc_counter.last_value + 1 returning last_value` — the row lock holds until the caller's transaction ends, which is what makes numbers gapless. Format: `f"{series}-{year}-{n:06d}"`, or `f"{series}-{plant_code}-{year}-{n:06d}"` when `plant_code` is set (used by `BL` in Plan 4). Never commits.

- [ ] **Step 1: Write the failing tests**

```python
def test_algiers_day_crosses_midnight_before_utc():
    assert algiers_day(datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == date(2027, 1, 1)

def test_day_bounds_are_algiers_midnights():
    assert day_bounds_utc(date(2026, 11, 18)) == (datetime(2026, 11, 17, 23, 0, tzinfo=UTC), datetime(2026, 11, 18, 23, 0, tzinfo=UTC))

def test_numbers_are_consecutive_per_series_and_year(db):
    at = datetime(2026, 5, 1, 10, tzinfo=UTC)
    assert [next_number(db, "RC", at=at) for _ in range(2)] == ["RC-2026-000001", "RC-2026-000002"]
    assert next_number(db, "RC", at=datetime(2027, 1, 2, tzinfo=UTC)) == "RC-2027-000001"

def test_plant_series_are_independent(db):
    at = datetime(2026, 5, 1, tzinfo=UTC)
    assert next_number(db, "BL", at=at, plant_code="P1") == "BL-P1-2026-000001"
    assert next_number(db, "BL", at=at, plant_code="P2") == "BL-P2-2026-000001"

def test_year_follows_algiers_time(db):
    assert next_number(db, "RC", at=datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == "RC-2027-000001"

def test_rolled_back_number_is_reused(db):
    at = datetime(2026, 5, 1, tzinfo=UTC)
    next_number(db, "RC", at=at)
    sp = db.begin_nested(); next_number(db, "RC", at=at); sp.rollback()
    assert next_number(db, "RC", at=at) == "RC-2026-000002"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_clock.py tests/numbering -v` → FAIL (imports)
- [ ] **Step 3: Implement** `clock.py`, model, migration, `next_number`.
- [ ] **Step 4: Run** full suite (incl. `test_architecture.py`, `test_app_role.py`) → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(numbering): gapless yearly document numbers; Algiers clock helpers"`

---

### Task 3: `customers` module — Customers and Credit Limits

**Files:**
- Create: `src/oualimp/money.py`, `modules/customers/{__init__.py, models.py, service.py, schemas.py, api.py}`, `alembic/versions/0008_customers.py`
- Modify: `main.py`, `all_models.py`, `modules/identity/schemas.py` (import `MAX_AMOUNT` from `oualimp.money` instead of its own constant)
- Test: `tests/customers/test_customers_api.py`, `tests/customers/test_credit_limit.py`, `tests/test_routes_require_login.py`

**Interfaces:**
- Consumes: `require_roles`, `CurrentUser`, `get_role_ceiling` (identity); `record_event` (audit).
- Produces:
  - `oualimp.money`: `MAX_AMOUNT = Decimal("999999999999.99")`; `Money = Annotated[Decimal, Field(ge=0, le=MAX_AMOUNT, decimal_places=2)]`; `PositiveMoney` (same with `gt=0`); `to_str(value: Decimal) -> str` (2 places, no `-0.00`).
  - `class CustomerKind(StrEnum)`: `BUSINESS="business"`, `INDIVIDUAL="individual"`.
  - Table `customer(id, kind, name varchar(120) null, company_name varchar(160) null, phone varchar(16) null, nif varchar(20) null, rc varchar(32) null, credit_limit numeric(14,2) not null default 0, active bool default true, created_at)`; partial unique index on `nif where nif is not null`; check `credit_limit >= 0`; check `(kind='individual' and name is not null) or (kind='business' and company_name is not null)`.
  - `Customer.display_name` property: `company_name` for business, else `name`.
  - Service (exported): `get_customer(db, customer_id: UUID) -> Customer` (raises `CustomerError("customer_not_found")`), `search_customers(db, q: str, *, include_inactive: bool, limit: int) -> list[Customer]` (case-insensitive `ilike` on name, company_name, phone, nif; ordered by display name), `create_customer(db, data: CustomerIn, actor: CurrentUser) -> Customer`, `update_customer(db, customer_id, data: CustomerPatch, actor) -> Customer`, `set_credit_limit(db, customer_id, amount: Decimal, actor: CurrentUser) -> Customer`. `class CustomerError(Exception)` with `.code`.
  - Normalisation: phone strip `[\s.\-]` → `^\+?\d{9,15}$` else `phone_invalid`; NIF strip spaces → `^\d{15,20}$` else `nif_invalid`; text fields trimmed, `SAFE_TEXT`; empty strings → `None`.
  - Routes (`/api/customers`, `require_roles(COMMERCIAL_AGENT, CASHIER, MANAGER)` unless stated):
    - `GET ?q=&include_inactive=false&limit=50` (limit ≤ 100) → `list[CustomerOut]`
    - `POST` → 201 `CustomerOut`; `GET /{id}`; `PATCH /{id}` (any of `kind, name, company_name, phone, nif, rc, active`; `active` only Manager → else 403 `forbidden_role`)
    - `PUT /{id}/credit-limit` body `{credit_limit: Money}` — `require_roles(COMMERCIAL_AGENT, MANAGER)`; above `get_role_ceiling(actor.role).credit_limit_max` (NULL = unlimited) → 403 `credit_limit_above_ceiling`. Locks the customer row (`with_for_update`). Audit `customer.credit_limit_changed` `{"from", "to", "ceiling"}` only when the value changes.
    - `CustomerOut{id, kind, name, company_name, display_name, phone, nif, rc, credit_limit, active, created_at}`.
  - Errors: 404 `customer_not_found`, 409 `nif_taken`, 422 `name_required`, `company_name_required`, `phone_invalid`, `nif_invalid`.
  - Audit `customer.created` (`{"display_name", "kind"}`) and `customer.updated` (`changes()` of edited fields, same helper style as identity).

- [ ] **Step 1: Write the failing tests**

```python
# test_customers_api.py — fixtures agent_client, cashier_client, manager_client, guard_client
# (add a generic `client_as(db, role)` helper to conftest that creates the user with a Plant and logs in)
def test_create_business_and_find_it(agent_client):
    r = agent_client.post("/api/customers", json={"kind": "business", "company_name": " Sarl Batir ", "phone": "0550 12.34-56", "nif": "000116001234567"})
    assert r.status_code == 201
    c = r.json()
    assert (c["display_name"], c["phone"], c["credit_limit"]) == ("Sarl Batir", "0550123456", "0.00")
    assert [x["id"] for x in agent_client.get("/api/customers?q=batir").json()] == [c["id"]]
    assert agent_client.get("/api/customers?q=1234567").json()[0]["id"] == c["id"]

def test_kind_rules(agent_client):
    assert agent_client.post("/api/customers", json={"kind": "individual", "company_name": "X"}).json() == {"detail": "name_required"}
    assert agent_client.post("/api/customers", json={"kind": "business", "name": "Ali"}).json() == {"detail": "company_name_required"}

def test_duplicate_nif(agent_client):
    body = {"kind": "business", "company_name": "A", "nif": "000116001234567"}
    agent_client.post("/api/customers", json=body)
    r = agent_client.post("/api/customers", json=body | {"company_name": "B"})
    assert (r.status_code, r.json()) == (409, {"detail": "nif_taken"})

@pytest.mark.parametrize("field,value,code", [("phone", "12ab", "phone_invalid"), ("nif", "123", "nif_invalid")])
def test_bad_identifiers(agent_client, field, value, code):
    assert agent_client.post("/api/customers", json={"kind": "individual", "name": "Ali", field: value}).json() == {"detail": code}

def test_only_manager_deactivates(agent_client, manager_client, customer):
    assert agent_client.patch(f"/api/customers/{customer.id}", json={"active": False}).status_code == 403
    assert manager_client.patch(f"/api/customers/{customer.id}", json={"active": False}).json()["active"] is False
    assert manager_client.get("/api/customers?q=" + customer.name).json() == []

def test_gate_guard_has_no_access(guard_client):
    assert guard_client.get("/api/customers").json() == {"detail": "forbidden_role"}

# test_credit_limit.py
def test_limit_up_to_ceiling(db, agent_client, customer):
    set_ceiling(db, Role.COMMERCIAL_AGENT, "100000.00")
    url = f"/api/customers/{customer.id}/credit-limit"
    assert agent_client.put(url, json={"credit_limit": "100000.00"}).json()["credit_limit"] == "100000.00"
    r = agent_client.put(url, json={"credit_limit": "100000.01"})
    assert (r.status_code, r.json()) == (403, {"detail": "credit_limit_above_ceiling"})

def test_cashier_cannot_set_limit(cashier_client, customer):
    assert cashier_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "1.00"}).json() == {"detail": "forbidden_role"}

def test_admin_is_unlimited(admin_client, customer):
    assert admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "999999999999.99"}).status_code == 200

def test_agent_may_lower_a_higher_limit(db, agent_client, customer):
    customer.credit_limit = Decimal("500000"); set_ceiling(db, Role.COMMERCIAL_AGENT, "100000.00")
    assert agent_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "0"}).status_code == 200

def test_limit_change_is_audited_once(admin_client, customer):
    for _ in range(2): admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "250000.00"})
    events = [e for e in admin_client.get("/api/admin/audit").json()["items"] if e["action"] == "customer.credit_limit_changed"]
    assert len(events) == 1 and events[0]["data"] == {"from": "0.00", "to": "250000.00", "ceiling": None}

@pytest.mark.parametrize("bad", ["-1", "1.001", "1000000000000.00", "abc"])
def test_limit_rejects_bad_amounts(admin_client, customer, bad):
    assert admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": bad}).json() == {"detail": "invalid_request"}

# tests/test_routes_require_login.py — like test_admin_routes_protected: walk create_app().openapi()["paths"];
# every route except /api/health and POST /api/auth/login answers 401 not_authenticated without a cookie.
```

- [ ] **Step 2: Run** `uv run pytest tests/customers tests/test_routes_require_login.py -v` → FAIL
- [ ] **Step 3: Implement** money helpers, model, migration, service, schemas, router; mount in `main.py`.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(customers): customers, search, credit limits within role ceiling, audited"`

---

### Task 4: `accounts` module — the Customer Account ledger

**Files:**
- Create: `modules/accounts/{__init__.py, models.py, service.py, schemas.py, api.py}`, `alembic/versions/0009_accounts.py`
- Modify: `main.py`, `all_models.py`
- Test: `tests/accounts/test_ledger.py`, `tests/accounts/test_account_api.py`

**Interfaces:**
- Consumes: `get_customer` (customers), `require_roles` (identity), `now_utc` (clock).
- Produces:
  - `class EntryKind(StrEnum)`: `opening_balance, deposit, order_charge, order_credit, adjustment, reversal`.
  - Table `account_entry(id uuid pk, seq bigint identity always unique, customer_id fk customer not null, at timestamptz, kind, amount numeric(14,2), label varchar(32) null, ref_type varchar(32) null, ref_id uuid null, actor_id uuid null, actor_name varchar(64) null, note varchar(500) null)`; checks `amount <> 0`, `kind <> 'deposit' or amount > 0`, `kind <> 'order_charge' or amount < 0`; index `(customer_id, seq)`. Append-only trigger like `audit_event` (UPDATE/DELETE/TRUNCATE refused), and `REVOKE UPDATE, DELETE, TRUNCATE … FROM oualimp_app`.
  - `post_entry(db, *, customer_id: UUID, kind: EntryKind, amount: Decimal, actor: CurrentUser | None, label: str | None = None, ref_type: str | None = None, ref_id: UUID | None = None, note: str | None = None) -> AccountEntry` — takes `pg_advisory_xact_lock(hashtextextended(:customer_id, 0))` first (Plan 3's credit check needs balance-read-then-post to be atomic per Customer), never commits.
  - `balance(db, customer_id) -> Decimal` (`coalesce(sum, 0)`).
  - `statement(db, customer_id, *, limit: int, before: int | None) -> tuple[list[StatementLine], int | None]` newest first; `StatementLine` carries `balance_after` = `sum(amount) over (order by seq)` computed over the customer's whole history, then paged.
  - Route `GET /api/customers/{customer_id}/account?limit=50&before=<seq>` (`require_roles(COMMERCIAL_AGENT, CASHIER, MANAGER)`, limit ≤ 200) → `AccountOut{customer_id, balance, debt, credit_limit, available_credit, entries: [EntryOut{seq, at, kind, amount, balance_after, label, note, actor_name}], next_before}`; `debt = max(0, −balance)`; `available_credit = credit_limit + balance` (may be negative). 404 `customer_not_found`.

- [ ] **Step 1: Write the failing tests**

```python
def test_balance_is_sum_of_entries(db, customer, cashier_user):
    post_entry(db, customer_id=customer.id, kind=EntryKind.DEPOSIT, amount=Decimal("1000.00"), actor=cashier_user)
    post_entry(db, customer_id=customer.id, kind=EntryKind.ORDER_CHARGE, amount=Decimal("-1500.50"), actor=None)
    assert balance(db, customer.id) == Decimal("-500.50")

@pytest.mark.parametrize("kind,amount", [(EntryKind.DEPOSIT, "-1"), (EntryKind.ORDER_CHARGE, "5"), (EntryKind.ADJUSTMENT, "0")])
def test_sign_rules(db, customer, kind, amount):
    with pytest.raises(IntegrityError), db.begin_nested():
        post_entry(db, customer_id=customer.id, kind=kind, amount=Decimal(amount), actor=None)

@pytest.mark.parametrize("sql", ["update account_entry set amount = 1", "delete from account_entry", "truncate account_entry"])
def test_entries_are_append_only(db, customer, sql):
    post_entry(db, customer_id=customer.id, kind=EntryKind.DEPOSIT, amount=Decimal("1"), actor=None)
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text(sql))

def test_statement_has_running_balance_and_pages(agent_client, db, customer):
    for a in ("100.00", "-30.00", "50.00"):
        post_entry(db, customer_id=customer.id, kind=EntryKind.ADJUSTMENT, amount=Decimal(a), actor=None)
    customer.credit_limit = Decimal("200.00"); db.flush()
    first = agent_client.get(f"/api/customers/{customer.id}/account?limit=2").json()
    assert (first["balance"], first["debt"], first["available_credit"]) == ("120.00", "0.00", "320.00")
    assert [e["balance_after"] for e in first["entries"]] == ["120.00", "70.00"]
    rest = agent_client.get(f"/api/customers/{customer.id}/account?limit=2&before={first['next_before']}").json()
    assert [e["balance_after"] for e in rest["entries"]] == ["100.00"] and rest["next_before"] is None

def test_debt_shown_when_negative(agent_client, db, customer):
    post_entry(db, customer_id=customer.id, kind=EntryKind.ORDER_CHARGE, amount=Decimal("-75.00"), actor=None)
    assert agent_client.get(f"/api/customers/{customer.id}/account").json()["debt"] == "75.00"
```

- [ ] **Step 2: Run** `uv run pytest tests/accounts -v` → FAIL
- [ ] **Step 3: Implement** model, migration (trigger + revoke), service, router.
- [ ] **Step 4: Run** full suite (incl. `test_app_role.py`) → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(accounts): append-only customer account ledger and statement"`

---

### Task 5: `cashdesk` — Deposits, Receipts, cancellation

**Files:**
- Create: `modules/cashdesk/{__init__.py, models.py, deposits.py, schemas.py, api.py}`, `alembic/versions/0010_cashdesk.py` (also creates `cash_closing`, used in Task 6)
- Modify: `config.py` (`company_name: str = "OualiMP"`), `main.py`, `all_models.py`
- Test: `tests/cashdesk/test_deposits_api.py`, `tests/cashdesk/test_cancel_deposit.py`

**Interfaces:**
- Consumes: `next_number` (numbering), `get_customer` (customers), `post_entry`, `balance`, `EntryKind` (accounts), `record_event` (audit), `now_utc`, `algiers_day`, `day_bounds_utc` (clock), `PositiveMoney` (money).
- Produces:
  - `class DepositMethod(StrEnum)`: `cash, cheque, transfer, card, bank_deposit`.
  - Table `deposit(id, number varchar(20) unique, customer_id fk, method, amount numeric(14,2) check > 0, reference varchar(40) null, bank varchar(80) null, note varchar(500) null, cashier_id uuid, cashier_name varchar(64), at timestamptz, cancelled_at null, cancelled_by uuid null, cancel_reason varchar(500) null)`; index `(cashier_id, at)`.
  - Table `cash_closing(id, cashier_id, cashier_name, day date, expected_cash, counted_cash, difference numeric(14,2), note null, at, unique(cashier_id, day))`.
  - `record_deposit(db, *, customer_id, method, amount, reference, bank, note, actor) -> Deposit`. Order of work: validate everything (customer exists and active, reference/bank rules, desk not closed) **before** `next_number("RC", at=now)`, then insert Deposit, then `post_entry(kind=DEPOSIT, amount, label=number, ref_type="deposit", ref_id=id)`.
  - `cancel_deposit(db, deposit_id, *, reason: str, actor) -> Deposit`: sets `cancelled_*`, posts `post_entry(kind=REVERSAL, amount=-amount, label=number, ref_type="deposit", ref_id=id, note=reason)`, audit `deposit.cancelled` `{"number", "amount", "method", "customer_id", "reason"}`. Locks the deposit row.
  - Routes:
    - `POST /api/deposits` (`require_roles(CASHIER)`) body `{customer_id, method, amount: PositiveMoney, reference?, bank?, note?}` → 201 `DepositOut{id, number, at, customer_id, customer_name, method, amount, reference, bank, note, cashier_name, cancelled_at, cancel_reason, balance_after}`.
    - `GET /api/deposits?day=YYYY-MM-DD&customer_id=` (`require_roles(CASHIER, MANAGER)`; Cashier sees only own; default day = today in Algiers) → `list[DepositOut]` oldest first.
    - `GET /api/deposits/{id}/receipt` (`CASHIER, MANAGER`; a Cashier only own) → `ReceiptOut{company_name, number, at, customer: {display_name, phone, nif}, method, amount, reference, bank, cashier_name, cancelled_at}`.
    - `POST /api/deposits/{id}/cancel` body `{reason: 3–500 chars SAFE_TEXT}` (`CASHIER, MANAGER`).
  - Errors: 404 `customer_not_found`, `deposit_not_found` (also for another Cashier's Deposit); 422 `customer_inactive`, `reference_required`, `bank_required`; 409 `already_cancelled`, `cash_desk_closed`; 403 `cancel_not_allowed` (Cashier: not own, not the same Algiers day, or that day closed).

- [ ] **Step 1: Write the failing tests**

```python
def deposit(c, customer, **kw):
    return c.post("/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "15000.00"} | kw)

def test_deposit_credits_account_and_numbers_receipt(cashier_client, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    r = deposit(cashier_client, customer)
    assert r.status_code == 201
    d = r.json()
    assert (d["number"], d["balance_after"], d["customer_name"]) == ("RC-2026-000001", "15000.00", customer.display_name)
    entry = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"][0]
    assert (entry["kind"], entry["label"], entry["amount"]) == ("deposit", "RC-2026-000001", "15000.00")
    assert deposit(cashier_client, customer).json()["number"] == "RC-2026-000002"

@pytest.mark.parametrize("extra,code", [
    ({"method": "cheque", "bank": "BNA"}, "reference_required"),
    ({"method": "cheque", "reference": "123"}, "bank_required"),
    ({"method": "transfer"}, "reference_required"),
])
def test_method_details_required(cashier_client, customer, extra, code):
    assert deposit(cashier_client, customer, **extra).json() == {"detail": code}

def test_failed_deposit_leaves_no_gap(cashier_client, customer):
    deposit(cashier_client, customer, method="cheque")                       # refused
    assert deposit(cashier_client, customer).json()["number"].endswith("000001")

@pytest.mark.parametrize("amount", ["0", "-5", "1.001", "1000000000000.00"])
def test_bad_amounts(cashier_client, customer, amount):
    assert deposit(cashier_client, customer, amount=amount).json() == {"detail": "invalid_request"}

def test_inactive_customer_refused(cashier_client, db, customer):
    customer.active = False; db.flush()
    assert deposit(cashier_client, customer).json() == {"detail": "customer_inactive"}

def test_agent_cannot_record_deposit(agent_client, customer):
    assert deposit(agent_client, customer).json() == {"detail": "forbidden_role"}

def test_receipt(cashier_client, customer):
    d = deposit(cashier_client, customer, method="cheque", reference="0012", bank="BNA").json()
    rc = cashier_client.get(f"/api/deposits/{d['id']}/receipt").json()
    assert rc["company_name"] == "OualiMP" and rc["customer"]["display_name"] == customer.display_name and rc["reference"] == "0012"

def test_cashier_lists_only_own_deposits(cashier_client, cashier2_client, manager_client, customer): ...
    # each cashier records one; cashier sees 1, manager sees 2; cashier2 GET receipt of cashier's → 404 deposit_not_found

def test_deposit_just_after_algiers_midnight(cashier_client, customer, freezer):
    freezer.move_to("2026-12-31T23:30:00Z")
    assert deposit(cashier_client, customer).json()["number"] == "RC-2027-000001"
    assert len(cashier_client.get("/api/deposits?day=2027-01-01").json()) == 1

# test_cancel_deposit.py
def test_cancel_reverses_and_audits(cashier_client, admin_client, customer):
    d = deposit(cashier_client, customer).json()
    r = cashier_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "Mauvais client"})
    assert r.json()["cancelled_at"] is not None
    acct = cashier_client.get(f"/api/customers/{customer.id}/account").json()
    assert acct["balance"] == "0.00" and acct["entries"][0]["kind"] == "reversal" and acct["entries"][0]["amount"] == "-15000.00"
    ev = admin_client.get("/api/admin/audit").json()  # newest event: deposit.cancelled with number, amount "15000.00", reason
    assert cashier_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "again"}).json() == {"detail": "already_cancelled"}

def test_cashier_cannot_cancel_yesterdays_deposit_manager_can(cashier_client, manager_client, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z"); d = deposit(cashier_client, customer).json()
    freezer.move_to("2026-11-19T09:00:00Z")
    assert cashier_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "erreur"}).json() == {"detail": "cancel_not_allowed"}
    assert manager_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "erreur"}).status_code == 200

def test_cancelled_number_is_not_reused(cashier_client, customer):
    d = deposit(cashier_client, customer).json(); cashier_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "erreur"})
    assert deposit(cashier_client, customer).json()["number"].endswith("000002")
```

- [ ] **Step 2: Run** `uv run pytest tests/cashdesk -v` → FAIL
- [ ] **Step 3: Implement** models, migration, `deposits.py`, schemas, router.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(cashdesk): deposits with RC receipts, cancellation by reversal, audited"`

---

### Task 6: Cash Closing

**Files:**
- Create: `modules/cashdesk/closings.py`
- Modify: `modules/cashdesk/{deposits.py, schemas.py, api.py, __init__.py}`
- Test: `tests/cashdesk/test_cash_closing.py`

**Interfaces:**
- Consumes: Task 5 tables, `day_bounds_utc`, `algiers_day`, `record_event`.
- Produces:
  - `expected_cash(db, cashier_id, day: date) -> tuple[Decimal, int]` — sum and count of that Cashier's non-cancelled `cash` Deposits with `at` in `day_bounds_utc(day)`.
  - `is_closed(db, cashier_id, day) -> bool` — used by `record_deposit` (409 `cash_desk_closed` when today is closed) and by the Cashier branch of `cancel_deposit` (`cancel_not_allowed`).
  - `close_cash_desk(db, *, day: date, counted_cash: Decimal, note: str | None, actor) -> CashClosing` — stores the expected amount as a snapshot (later Manager cancellations don't rewrite history); `difference = counted − expected`; audit `cash_closing.created` `{"day", "expected_cash", "counted_cash", "difference"}`.
  - Routes (`/api/cash-closings`):
    - `GET /preview?day=` (`CASHIER`) → `ClosingPreviewOut{day, expected_cash, cash_deposit_count, closed: ClosingOut | None}`.
    - `POST` (`CASHIER`) body `{day?: date (default today Algiers), counted_cash: Money, note?}` → 201 `ClosingOut{id, day, cashier_name, expected_cash, counted_cash, difference, note, at}`.
    - `GET ?day=` (`CASHIER, MANAGER`; Cashier own only) → `list[ClosingOut]`.
  - Errors: 409 `already_closed`; 422 `note_required` (difference ≠ 0 and no note); 422 `day_in_future`.

- [ ] **Step 1: Write the failing tests**

```python
def test_expected_counts_only_live_cash_of_this_cashier_today(cashier_client, cashier2_client, customer, freezer):
    freezer.move_to("2026-11-18T08:00:00Z")
    deposit(cashier_client, customer, amount="1000.00")
    deposit(cashier_client, customer, method="card", reference="A1", amount="500.00")
    cancelled = deposit(cashier_client, customer, amount="300.00").json()
    cashier_client.post(f"/api/deposits/{cancelled['id']}/cancel", json={"reason": "erreur"})
    deposit(cashier2_client, customer, amount="700.00")
    freezer.move_to("2026-11-17T22:30:00Z"); deposit(cashier_client, customer, amount="50.00")   # 23:30 Algiers, previous day
    freezer.move_to("2026-11-18T18:00:00Z")
    p = cashier_client.get("/api/cash-closings/preview").json()
    assert (p["day"], p["expected_cash"], p["cash_deposit_count"], p["closed"]) == ("2026-11-18", "1000.00", 1, None)

def test_close_with_difference_needs_note(cashier_client, customer):
    deposit(cashier_client, customer, amount="1000.00")
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "990.00"}).json() == {"detail": "note_required"}
    c = cashier_client.post("/api/cash-closings", json={"counted_cash": "990.00", "note": "Billet manquant"}).json()
    assert (c["expected_cash"], c["difference"]) == ("1000.00", "-10.00")

def test_closed_desk_refuses_deposits_and_second_closing(cashier_client, customer):
    cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"})
    assert deposit(cashier_client, customer).json() == {"detail": "cash_desk_closed"}
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"}).json() == {"detail": "already_closed"}

def test_forgotten_day_can_be_closed_later_but_not_future(cashier_client, freezer):
    freezer.move_to("2026-11-19T09:00:00Z")
    assert cashier_client.post("/api/cash-closings", json={"day": "2026-11-18", "counted_cash": "0.00"}).status_code == 201
    assert cashier_client.post("/api/cash-closings", json={"day": "2026-11-20", "counted_cash": "0.00"}).json() == {"detail": "day_in_future"}

def test_closing_is_audited_and_visible_to_manager(cashier_client, manager_client, admin_client): ...
    # after POST: manager GET /api/cash-closings?day=<today> has 1 item; newest audit event action == "cash_closing.created", data money as strings
```

- [ ] **Step 2: Run** `uv run pytest tests/cashdesk/test_cash_closing.py -v` → FAIL
- [ ] **Step 3: Implement** `closings.py`, wire `is_closed` into deposits, routes.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(cashdesk): end-of-day cash closing"`

---

### Task 7: Web — role-based menu and Customer pages

**Files:**
- Create: `apps/web/src/layout/nav.ts`, `src/customers/{CustomersPage, CustomerForm, CustomerPage, CreditLimitForm, CustomerPicker}.tsx` + `CustomersPage.test.tsx`, `CustomerPage.test.tsx`
- Modify: `src/layout/AppShell.tsx` (+ test), `src/App.tsx`, `src/i18n/fr.json`, `src/format.ts` (+ test), `src/test/server.ts`; regenerate `packages/contracts`
- Modify: `apps/api/tests/test_openapi_export.py` (assert `/api/customers`, `/api/customers/{customer_id}/account`, `/api/deposits`, `/api/cash-closings` in paths)

**Interfaces:**
- Consumes: Task 3–4 endpoints via `api` client; `parseDecimalInput`, `looksLikeGroupedThousands`, `formatDzd`.
- Produces:
  - `nav.ts`: `navFor(role: Role): { to: string; label: string }[]`. commercial_agent → Clients; cashier → Caisse (`/cash/deposits/new`), Versements du jour (`/cash/deposits`), Clients, Clôture de caisse (`/cash/closing`); manager → Clients, Versements, Clôtures (`/cash/closings`); admin → everything above + Sites, Utilisateurs, Plafonds, Journal. Gate guard → none (home "Bienvenue"). The navbar shows whenever the list is non-empty (replaces the `isAdmin` checks in `AppShell`).
  - Routes: `/customers`, `/customers/:id` under `RequireAuth roles={["commercial_agent","cashier","manager","admin"]}`.
  - `format.ts`: `formatDateTime(iso)` (`dd/MM/yyyy HH:mm`, `Africa/Algiers`; move the formatter out of `AuditPage`) and `todayAlgiers(): string` (`YYYY-MM-DD`).
  - `<CustomerPicker value onChange>`: Mantine `Select` searchable, queries `GET /api/customers?q=` (debounced 250 ms, min 2 chars), option label `display_name — phone`; reused by the Deposit page.
  - Customer page: details + "Modifier" (CustomerForm modal), account card *Solde / Dette / Limite de crédit / Crédit disponible* (`formatDzd`), "Modifier la limite" button only for commercial_agent, manager, admin (CreditLimitForm modal: same ambiguous-amount rule as `CeilingsPage`), statement table (*Date, Opération, Pièce, Montant, Solde*) with "Charger plus" via `before`. Deactivate switch only for manager/admin.
  - i18n keys: `customers.*`, `account.*`, `entryKinds.<kind>` (Solde d'ouverture, Versement, Commande, Avoir commande, Ajustement, Annulation), `methods.<method>`, and an `errors.*` entry for every new API code from Tasks 3–6.

- [ ] **Step 1: Write the failing tests**

```tsx
it("cashier sees cash desk menu, not admin menu", async () => {
  mockMe({ role: "cashier" }); renderApp("/");
  expect(await screen.findByRole("link", { name: "Caisse" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Utilisateurs" })).toBeNull();
});
it("gate guard sees no menu", async () => { /* mockMe gate_guard → "Bienvenue", no navigation links */ });

it("searching customers queries the API with q", async () => {
  // type "bat" in "Rechercher un client" → MSW receives ?q=bat → row "Sarl Batir" visible
});
it("creating a business without company name shows French error", async () => {
  // MSW POST → 422 company_name_required → t("errors.company_name_required") visible
});
it("customer page shows debt and running balance", async () => {
  // account {balance:"-75.00", debt:"75.00", credit_limit:"100000.00", available_credit:"99925.00", entries:[…]}
  // → "Dette" card shows formatDzd("75.00"); first row Solde formatDzd("-75.00")
});
it("credit limit '150.000' is refused as ambiguous and not sent", async () => { /* no PUT received */ });
it("credit limit above ceiling shows French error", async () => { /* PUT → 403 credit_limit_above_ceiling */ });
it("cashier has no 'Modifier la limite' button", async () => {});
```

- [ ] **Step 2: Run** `pnpm --filter web test src/customers src/layout` → FAIL
- [ ] **Step 3: Implement** `pnpm gen:contracts`, nav, pages, routes, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck && uv run pytest tests/test_openapi_export.py` → PASS; second `pnpm gen:contracts` leaves `git diff --exit-code packages/contracts` clean.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): role-based menu; customer search, details, account statement, credit limit"`

---

### Task 8: Web — cash desk, Receipt print, Cash Closing

**Files:**
- Create: `src/cash/{DepositPage, DepositsPage, ReceiptPage, ClosingPage, ClosingsPage}.tsx` + one `.test.tsx` each, `src/cash/receipt.css`
- Modify: `src/App.tsx`, `src/i18n/fr.json`, `src/test/server.ts`

**Interfaces:**
- Consumes: Task 5–6 endpoints; `CustomerPicker`, `parseDecimalInput`, `looksLikeGroupedThousands`, `formatDzd`, `formatDateTime`, `todayAlgiers`.
- Produces:
  - Routes under `RequireAuth`: `/cash/deposits/new`, `/cash/closing` (`cashier`, `admin`); `/cash/deposits`, `/cash/closings` (`cashier`, `manager`, `admin`); `/cash/receipts/:id` (`cashier`, `manager`, `admin`).
  - **DepositPage:** CustomerPicker, method `SegmentedControl` (5 French labels), amount, *Référence* shown for cheque/transfer/bank_deposit/card (required except card), *Banque* for cheque/bank_deposit, note. Submit disabled until valid; on 201 navigate to `/cash/receipts/<id>`. On `cash_desk_closed` show the French error with a link to `/cash/closing`.
  - **DepositsPage:** day picker (default `todayAlgiers()`), table (*N° reçu, Heure, Client, Mode, Montant, Statut*), totals per method of non-cancelled Deposits, row actions *Reçu* and *Annuler* (modal with mandatory reason, 3+ chars). Cancelled rows struck through with "Annulé".
  - **ReceiptPage:** A5 layout (`@page { size: A5; margin: 10mm }`; header/nav hidden with `@media print`), company name, "REÇU DE VERSEMENT", number, date/time (Algiers), customer name, phone, NIF, method, reference, bank, amount (`formatDzd`), cashier, signature boxes *Le caissier* / *Le client*; "ANNULÉ" banner when `cancelled_at`; *Imprimer* button calls `window.print()`.
  - **ClosingPage:** shows `expected_cash` and cash Deposit count from `/preview`; *Espèces comptées* input; live *Écart* (counted − expected, coloured red when ≠ 0); note required when écart ≠ 0; after success, or when `closed` is set, shows the closing read-only.
  - **ClosingsPage:** day picker, table (*Caissier, Attendu, Compté, Écart, Note, Heure*).

- [ ] **Step 1: Write the failing tests**

```tsx
it("cheque deposit requires reference and bank before submit", async () => { /* choose Chèque → fields visible, submit disabled until both filled */ });
it("amount '150.000' is refused as ambiguous", async () => { /* error text, no POST */ });
it("successful deposit opens the receipt", async () => { /* POST 201 {id:"d1"} → GET receipt d1 → "RC-2026-000001" and formatDzd("15000.00") visible */ });
it("closed desk error links to the closing page", async () => { /* POST 409 cash_desk_closed */ });
it("deposits list totals only non-cancelled per method", async () => { /* 2 cash (one cancelled) + 1 cheque → Espèces total excludes cancelled */ });
it("cancel requires a reason and posts it", async () => { /* MSW receives {reason:"Erreur de saisie"} */ });
it("receipt prints", async () => { /* spy window.print, click Imprimer → called once */ });
it("cancelled receipt shows ANNULÉ", async () => {});
it("closing shows écart and requires a note when non-zero", async () => { /* expected 1000.00, type 990 → Écart −10,00 DZD, submit disabled until note */ });
it("already-closed day shows closing read-only", async () => { /* preview.closed set → no input */ });
```

- [ ] **Step 2: Run** `pnpm --filter web test src/cash` → FAIL
- [ ] **Step 3: Implement** pages, routes, print CSS, translations.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS. Then in the dev app (`pnpm dev:db`, API, `pnpm --filter web dev`): as a cashier record a cheque Deposit, print preview the Receipt in the browser (A5, one page), cancel it, close the desk.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): cash desk deposits, A5 receipt, cancellation, cash closing"`

---

### Task 9: Docs and end-to-end check

**Files:**
- Modify: `docs/adr/0003-audit-trail-tamper-evidence.md` (Consequences: the application now runs as `oualimp_app`; the remaining gap is the owner/superuser account, kept out of the app container except for migrations), `docs/architecture/overview.md` (§5: `account_entry` gains `seq`, `label`; `deposit` gains `cashier_name`, `cancel_*`; §7: application DB role), `README.md` (new env vars, `set-app-db-password`)
- Test: `infrastructure/docker/smoke.sh` (unchanged; rerun)

- [ ] **Step 1: Rebuild prod stack** `docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build && sh infrastructure/docker/smoke.sh` → passes.
- [ ] **Step 2: Walk the flow at `https://localhost`:** Admin sets the Commercial Agent ceiling to 100 000 DZD, creates an agent and a cashier; the agent creates a Customer and sets a 100 000 DZD limit (100 001 refused); the cashier records a 15 000 DZD cash Deposit, prints Receipt `RC-<year>-000001`, closes the desk with the right count; the Journal shows `customer.credit_limit_changed` and `cash_closing.created`; `docker compose … exec api oualimp audit-verify` → chain intact.
- [ ] **Step 3: Update docs** as listed.
- [ ] **Step 4: Run** `pnpm test:api && pnpm --filter web test && pnpm --filter web typecheck` → all PASS.
- [ ] **Step 5: Commit** — `git commit -m "docs: plan 2 data model, application DB role, setup"`

---

## Done when

- All suites and typecheck pass; `test_architecture.py` shows no cross-module internal imports; `test_app_role.py` passes with every table granted.
- The Task 9 walk-through works on the prod-like stack.
- Next: write Plan 3 (Pricing & Orders). It will use `post_entry` (with the per-Customer advisory lock) for `order_charge`, `balance` + `Customer.credit_limit` for the Payment Confirmation check, `next_number` unchanged, and `get_role_ceiling(...).discount_max_pct` for discounts.
