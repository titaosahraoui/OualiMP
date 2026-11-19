# Plan 6 — Admin Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Admin opens one page and sees, for a chosen period (default today):
- what the company delivered, sold and collected, company-wide and per Plant;
- the current customer debt;
- the things that need attention.

**Architecture:** A new read-only `dashboard` backend module (overview §4: "Read-only aggregates", no dependents). It computes everything in SQL from the other modules' public models and exposes one route, `GET /api/dashboard?from=&to=`, for Admins only. The response includes one row per Algiers day of the period. The web app gets `/admin/dashboard`, the Admin's first menu entry and landing page, with figures, tables and four charts.

**Tech Stack:** unchanged, plus two web dependencies for the charts: `@mantine/charts@7.17.8` (the same version as `@mantine/core`) and its peer `recharts@2.15.3`. Pin exact versions.

**Spec:** `docs/architecture/overview.md` (§1 MVP "Admin dashboard", §4 `dashboard` row, §6 Money, §7 Time, §8 row 6) + `GLOSSARY.md` (Admin "sees the company-wide dashboard") + the proposal agreed in conversation on 2026-11-19. That proposal: one Admin page defaulting to today with a period picker; company totals (m³ delivered, sales TTC, cash collected, total debt); one row per Plant; an attention list (pending confirmations, customers over their limit, Overrides).

## Global Constraints

The Plans 1–5 constraints still apply: `/api` prefix, `{"detail": "<code>"}` errors, French only in `fr.json`, money as 2-decimal strings, imports between modules only via `oualimp.modules.<name>`, services never commit. In addition:

- **Period:** `from` and `to` are Africa/Algiers calendar days, both inclusive. The UTC range is `[day_bounds_utc(from)[0], day_bounds_utc(to)[1])`. Both default to `algiers_day(now_utc())`. If `to < from`: 422 `range_invalid`. More than 366 days: 422 `range_too_long`.
- **Period figures** (filtered by the period):
  - **Delivered** = Withdrawals with status `exited` and `exited_at` in the period, paper ones included. `delivered_m3` is the sum of their quantities and `loads` is their count. Adjustments are not subtracted: this measures what left the gates.
  - **Sales TTC** = −Σ `amount` of `order_charge` entries (initial confirmations and increases) with `at` in the period.
  - **Credits TTC** = Σ `amount` of `order_credit` and `adjustment` entries with `at` in the period.
  - **Deposits** = Deposits with `cancelled_at is null` and `at` in the period: the total, and one line per method, with all 5 methods always listed. **Cash collected** = the `cash` line.
  - **Per Plant:** `delivered_m3` and `loads` (by `withdrawal.plant_id`), `orders_confirmed` (Orders with `confirmed_at` in the period), and `sales_ttc` (`order_charge` entries where `ref_type = 'order'`, joined to `concrete_order.plant_id`). Deposits have no Plant: the cash desk is company-wide.
  - **Cash Closing differences** = closings whose `day` is in the period and whose `difference` ≠ 0.
  - **Overrides granted** = `override.created_at` in the period, newest first, at most 50.
  - **Per day** (`days`): one row for every Algiers day of the period, in order, days with no activity included as zeros. Each row has `delivered_m3`, `loads`, `sales_ttc`, `deposits_total` and `cash_collected`, with the same definitions as above. Group with `(ts AT TIME ZONE 'Africa/Algiers')::date`.
- **"Now" figures** (ignore the period):
  - Customer balance = Σ of all its entries. **Debt** = −balance when the balance is negative.
  - `total_debt` and `customers_in_debt`.
  - **Over limit** = debt > `credit_limit`, sorted by debt descending, at most 20.
  - Counts of sale Orders `awaiting_confirmation`, `pending` increases, and `created` (not yet exited) Withdrawals.
- **Totals** may exceed column limits (e.g. more than 9 999.99 m³ over a month). They are serialised as 2-decimal strings with no upper bound (`Total` type in `dashboard/schemas.py`), never with `Quantity` or `Money`.
- **Access:** Admin only (`require_roles()` with no extra roles → 403 `forbidden_role` for everyone else). No audit event: the dashboard only reads.

## Decisions this plan makes (not fixed by the spec — review before executing)

1. **Admin only.** Managers keep their existing pages. Opening the dashboard to Managers later is one dependency change.
2. **The Admin lands on the dashboard.** `/` redirects the Admin to `/admin/dashboard`, the way the Gate Guard is redirected to `/gate`. "Tableau de bord" becomes the Admin's first menu entry.
3. **Period presets:** Aujourd'hui, Hier, 7 derniers jours, Ce mois, plus two date inputs (Du / Au). The period is kept in the URL (`?from=&to=`) so a view can be bookmarked or shared.
4. **Four charts, chosen by what each one is for** (dataviz method; full specs in Task 4):
   1. **"Livré par jour"**: daily m³ as one-colour columns.
   2. **"Ventes et encaissements par jour"**: two lines in DA on one axis, sales and all deposits.
   3. **"Livré par centrale"**: m³ per Plant as ranked horizontal bars.
   4. **"Versements par mode"**: amount per payment method as ranked horizontal bars.

   The two daily charts need at least 2 days: for a single-day period they show the hint "Choisissez au moins 2 jours pour voir l'évolution" instead of a one-point chart. No pie or donut charts, and no second y-axis. Every chart has hover tooltips and a "Voir le tableau" table view.
5. **Over-limit customers link to their customer page.** Overrides link to their Order. Everything else is read-only text.
6. Also fixes issue #22 item 9: overview §4 lists `customers` as owning the import, and the `imports` row is removed.

## Review Focus

1. **Algiers day boundary.** A load exiting at `2026-11-18T23:30:00Z` is on Algiers day 2026-11-19 (00:30), so it counts in a `from=to=2026-11-19` period, not in 2026-11-18. (Task 1)
2. **Things that must not count.** Cancelled Deposits, cancelled or not-yet-exited Withdrawals, and `order_credit` entries counted as sales. A Deposit cancelled after the period still counts as cancelled. (Task 1)
3. **Internal Orders.** Their loads count in `delivered_m3` and `loads` for their Plant, but they add nothing to sales and have no Customer. (Task 1)
4. **Empty data.** A fresh database or a quiet day returns zeros, every active Plant listed with zeros, all 5 deposit methods with zero, and empty lists, never a 500. The page shows "0,00" figures and "Rien à signaler" instead of blank cards. (Tasks 1, 3)
5. **Big totals.** `delivered_m3 = 12000.00` and `sales_ttc = 1000000000000.00` serialise without a validation error. (Task 1)

---

## File Structure

```
apps/api/src/oualimp/modules/dashboard/
  __init__.py      public interface: router, dashboard_for
  schemas.py       Total type, DashboardOut and its row models
  service.py       period figures, "now" figures, dashboard_for()
  api.py           GET /api/dashboard (Admin only)
apps/api/src/oualimp/main.py                       include the router
apps/api/tests/dashboard/test_dashboard.py         (+ __init__.py if needed by the test layout)
apps/web/src/dashboard/DashboardPage.tsx (+ .test.tsx), queries.ts, period.ts (+ period.test.ts)
apps/web/src/dashboard/charts.ts (+ .test.ts), DashboardCharts.tsx (+ .test.tsx), viz.css   (Task 4)
apps/web/package.json (@mantine/charts, recharts), main.tsx (charts styles)
apps/web/src/App.tsx, layout/nav.ts, home/HomePage.tsx, i18n/fr.json, packages/contracts (regenerated)
docs/architecture/overview.md, README.md
```

---

### Task 1: Dashboard figures (API)

**Files:**
- Create: `apps/api/src/oualimp/modules/dashboard/{__init__,schemas,service,api}.py`, `apps/api/tests/dashboard/test_dashboard.py`
- Modify: `apps/api/src/oualimp/main.py` (include `dashboard.router`)

**Interfaces:**
- Consumes (all via their packages):
  - `concrete`: `Order`, `OrderKind`, `OrderStatus`, `OrderIncrease`, `IncreaseStatus`, `Withdrawal`, `WithdrawalStatus`
  - `accounts`: `AccountEntry`, `EntryKind`
  - `cashdesk`: `Deposit`, `DepositMethod`, `CashClosing`, `Override`
  - `customers`: `Customer`
  - `identity`: `Plant`, `require_roles`, `CurrentUser`
  - `clock`: `algiers_day`, `day_bounds_utc`, `now_utc`
- Produces:
  - `dashboard_for(db: Session, start: date, end: date) -> DashboardOut`. Raises `DashboardError("range_invalid" | "range_too_long")`.
  - `GET /api/dashboard?from=YYYY-MM-DD&to=YYYY-MM-DD` → `DashboardOut`.
  - `DashboardOut` fields (exact names; `Total` = unbounded 2-decimal string; `SignedMoney` for differences):
    - `from_day: date`, `to_day: date`
    - `delivered_m3: Total`, `loads: int`, `sales_ttc: Total`, `credits_ttc: Total`, `deposits_total: Total`, `cash_collected: Total`
    - `deposits_by_method: list[MethodRow]`, where `MethodRow{method: DepositMethod, count: int, amount: Total}`. All 5 methods, in `DepositMethod` order.
    - `plants: list[PlantRow]`, where `PlantRow{plant_id, code, name, delivered_m3: Total, loads: int, orders_confirmed: int, sales_ttc: Total}`. Every active Plant plus any inactive Plant with activity in the period, sorted by code.
    - `total_debt: Total`, `customers_in_debt: int`, `over_limit: list[OverLimitRow]`, where `OverLimitRow{customer_id, name, debt: Total, credit_limit: Money}`.
    - `awaiting_confirmation: int`, `pending_increases: int`, `unexited_withdrawals: int`
    - `closing_differences: list[ClosingRow]`, where `ClosingRow{day: date, cashier_name: str, difference: SignedMoney}`.
    - `overrides: list[OverrideRow]`, where `OverrideRow{order_id, order_number, customer_name, approved_by_name, reason, created_at: datetime, used: bool}`.
    - `days: list[DayRow]`, where `DayRow{day: date, delivered_m3: Total, loads: int, sales_ttc: Total, deposits_total: Total, cash_collected: Total}`. There is exactly one row per day from `from_day` to `to_day`.

- [ ] **Step 1: Write the failing tests** in `tests/dashboard/test_dashboard.py`. Use the concrete helpers (`confirmed_order` = 2.00 m³ collected B25 + Plastifiant, total 23 324.00, paid by a cash Deposit of the same amount), `priced_plant`, `client_for_plant` and `freezer`.

```python
def test_today_figures(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)                 # sale 23324.00, cash 23324.00
    w = agent_client.post(f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.50", "truck": "T1", "driver": "D1"}).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})
    agent_client.post(f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "0.50", "truck": "T2", "driver": "D2"})  # created, not exited
    d = admin_client.get("/api/dashboard").json()
    assert (d["from_day"], d["to_day"]) == ("2026-11-18", "2026-11-18")
    assert (d["delivered_m3"], d["loads"], d["sales_ttc"], d["credits_ttc"]) == ("1.50", 1, "23324.00", "0.00")
    assert (d["deposits_total"], d["cash_collected"]) == ("23324.00", "23324.00")
    assert [m["method"] for m in d["deposits_by_method"]] == [m.value for m in DepositMethod]
    p1 = next(p for p in d["plants"] if p["code"] == "P1")
    assert (p1["delivered_m3"], p1["loads"], p1["orders_confirmed"], p1["sales_ttc"]) == ("1.50", 1, 1, "23324.00")
    assert (d["unexited_withdrawals"], d["awaiting_confirmation"], d["pending_increases"]) == (1, 0, 0)

def test_algiers_day_boundary(...):        # exit at 2026-11-18T23:30:00Z counts for ?from=2026-11-19&to=2026-11-19, not for 2026-11-18
def test_days_cover_the_period(...):       # ?from=2026-11-16&to=2026-11-18 with activity only on the 18th:
                                           # [r["day"] for r in d["days"]] == ["2026-11-16", "2026-11-17", "2026-11-18"]; the 16th and 17th rows are all "0.00"/0;
                                           # the 18th row matches the period totals; the 23:30Z exit lands in the 19th row of a 18..19 period
def test_excluded_things(...):            # a cancelled deposit; a cancelled withdrawal; an early close (order_credit) counted in credits_ttc only, sales unchanged
def test_internal_order_delivers_without_sales(...):   # an approved internal order with one exited load: delivered_m3 and loads up, sales_ttc 0.00
def test_debt_and_over_limit(...):        # customer A balance -5000 with credit_limit 3000 (charge confirmed with an Override): over_limit == [{name, debt "5000.00", credit_limit "3000.00"}]; total_debt and customers_in_debt include a customer B at -1000 under its limit
def test_attention_lists(...):            # awaiting order -> awaiting_confirmation 1; pending increase -> 1; closing with difference -200.00 in period listed, 0.00 not; override granted today listed with order_number and used False
def test_period_validation(admin_client): # ?from=2026-11-19&to=2026-11-18 -> 422 range_invalid; 2025-01-01..2026-11-18 -> 422 range_too_long; bad date -> 422
def test_empty_database(admin_client, db, freezer):    # all totals "0.00", 5 methods at 0, lists empty, plants == every active plant with zeros
def test_admin_only(agent_client, cashier_client, manager_client, guard_client):  # each -> 403 forbidden_role
def test_big_totals_serialise():          # DashboardOut(... delivered_m3=Decimal("12000.00"), sales_ttc=Decimal("1000000000000.00") ...).model_dump(mode="json") has "12000.00"
```

- [ ] **Step 2: Run them to verify they fail.** `cd apps/api && uv run pytest tests/dashboard -q` → FAIL (`/api/dashboard` 404, import error)

- [ ] **Step 3: Implement.**
  - **Shape:** `service.py` has `_period_figures(db, lo, hi)` and `_now_figures(db)`, both called by `dashboard_for`.
  - **Queries:** each figure is one aggregate query (`func.coalesce(func.sum(...), 0)`, `group_by`). There are no per-row Python loops over Withdrawals or entries.
  - **Customer balances:** one grouped subquery over `account_entry`, joined to `customer`.
  - **API:** `api.py` maps `DashboardError` to 422.
  - **Tests module path:** check how `tests/concrete` imports `concrete.helpers` (a package with `__init__.py`), and do the same, importing those helpers.

- [ ] **Step 4: Verify.** `uv run pytest tests/dashboard -q` → PASS. Then `uv run pytest -q` → all pass, including `test_architecture.py` (module imports only via packages) and `test_routes_require_login.py`.

- [ ] **Step 5: Commit** `feat(api): admin dashboard figures`

### Task 2: Period helpers (web)

**Files:**
- Create: `apps/web/src/dashboard/period.ts`, `period.test.ts`

**Interfaces:**
- Produces:
  - `type Period = { from: string; to: string }` (ISO dates).
  - `algiersToday(now?: Date): string`
  - `presetPeriod(preset: "today" | "yesterday" | "last7" | "month", now?: Date): Period`
  - `periodFromSearch(params: URLSearchParams, now?: Date): Period`: falls back to today when either value is missing or not `YYYY-MM-DD`.

- [ ] **Step 1: Failing tests.** With `now = new Date("2026-11-18T23:30:00Z")` (Algiers 2026-11-19 00:30):
  - `algiersToday` → `"2026-11-19"`
  - `today` → 19..19
  - `yesterday` → 18..18
  - `last7` → `2026-11-13..2026-11-19`
  - `month` → `2026-11-01..2026-11-19`
  - `periodFromSearch(new URLSearchParams("from=2026-11-01&to=x"))` → today..today

- [ ] **Step 2: Run them to verify they fail.** `pnpm --filter web exec vitest run src/dashboard/period` → FAIL

- [ ] **Step 3: Implement.** Algiers is UTC+1 all year: shift by +1 h, then take the UTC date parts. This is the same rule as `PaperWithdrawalModal`.

- [ ] **Step 4: Run them to verify they pass**, then **Step 5: commit** `feat(web): dashboard period helpers`

### Task 3: Dashboard page (web)

**Files:**
- Create: `apps/web/src/dashboard/DashboardPage.tsx`, `DashboardPage.test.tsx`, `queries.ts` (`useDashboard(period: Period)`)
- Modify:
  - `App.tsx`: the `admin/dashboard` route under the existing `RequireAuth roles={["admin"]}`.
  - `layout/nav.ts`: `{ to: "/admin/dashboard", label: "nav.dashboard" }` first in the Admin's menu.
  - `home/HomePage.tsx`: redirect an Admin to `/admin/dashboard`.
  - `i18n/fr.json`, `packages/contracts` (`pnpm gen:contracts`).
  - The existing tests that assert the Admin's menu or home page (`layout/AppShell.test.tsx`, `home/HomePage.test.tsx`).

**Interfaces:**
- Consumes: Task 1's `DashboardOut`, Task 2's period helpers.

Layout (French copy is exact):

```
Tableau de bord                     [Aujourd'hui] [Hier] [7 derniers jours] [Ce mois]   Du [date] Au [date]
┌ Livré ─────────┐ ┌ Ventes TTC ────┐ ┌ Encaissé (espèces) ┐ ┌ Dette clients ──┐
│ 12,50 m³       │ │ 145 790,00 DA  │ │ 98 000,00 DA        │ │ 230 400,00 DA   │
│ 9 chargements  │ │ Avoirs : 2 100 │ │ Tous modes : 120 000 │ │ 14 clients      │
└────────────────┘ └────────────────┘ └─────────────────────┘ └─────────────────┘
[charts — Task 4: Livré par jour · Ventes et encaissements par jour · Livré par centrale · Versements par mode]
Par centrale: Centrale | Livré (m³) | Chargements | Commandes confirmées | Ventes TTC
Versements par mode: Espèces | Chèque | Virement | … (count, amount)
À surveiller: Commandes à confirmer N · Augmentations en attente N · Bons non sortis N
  Clients au-delà de leur limite (link to customer) · Écarts de caisse · Dépassements accordés (link to order)
  — when every list is empty and the counts are 0: "Rien à signaler"
```

- [ ] **Step 1: Failing tests** (msw, `ADMIN` from `test/server`):
  - The page loads `/api/dashboard?from=<today>&to=<today>` and shows "12,50 m³", "145 790,00 DA" and the P1 row.
  - Clicking "7 derniers jours" refetches with the new period and updates the URL.
  - Typing Du/Au dates refetches, and `to < from` shows the French message for `range_invalid` from the API.
  - An over-limit customer links to `/customers/<id>`, and an override links to `/orders/<id>`.
  - An all-zero response shows "Rien à signaler".
  - An Admin opening `/` lands on the dashboard.
  - A manager opening `/admin/dashboard` is refused, as for other admin pages.
  - The Admin's menu starts with "Tableau de bord".

- [ ] **Step 2: Run them to verify they fail.** `pnpm --filter web exec vitest run src/dashboard src/layout src/home` → FAIL

- [ ] **Step 3: Implement** with Mantine (`SimpleGrid` of `Card`s, `Table`s, `SegmentedControl` or `Button.Group` for presets, `TextInput type="date"`). Use `formatDzd` for money and `{value} m³` for volumes. Error codes go in `errors` in `fr.json`:
  - `range_invalid`: "La date de fin est avant la date de début"
  - `range_too_long`: "Période trop longue (366 jours maximum)"

- [ ] **Step 4: Verify.** `pnpm --filter web typecheck && pnpm --filter web test` → all pass.

- [ ] **Step 5: Commit** `feat(web): admin dashboard page`

### Task 4: Charts (web)

**Files:**
- Create:
  - `apps/web/src/dashboard/charts.ts` + `charts.test.ts`: pure data mapping.
  - `apps/web/src/dashboard/DashboardCharts.tsx` + `DashboardCharts.test.tsx`.
  - `apps/web/src/dashboard/viz.css`: colour tokens.
- Modify:
  - `apps/web/package.json`: `"@mantine/charts": "7.17.8"`, `"recharts": "2.15.3"`.
  - `apps/web/src/main.tsx`: `import "@mantine/charts/styles.css"`.
  - `DashboardPage.tsx`: render `<DashboardCharts data={…} />` between the figure cards and the per-Plant table.
  - `fr.json`. (`src/test/setup.ts` already stubs `ResizeObserver` and `matchMedia`, which recharts needs in jsdom.)

The app uses `MantineProvider defaultColorScheme="auto"`, so it follows the computer's light or dark setting: both palettes below are really used.

**Interfaces:**
- Consumes: Task 1's `DashboardOut.days`, `.plants` and `.deposits_by_method`.
- Produces:
  - `dailySeries(days: DayRow[]): { day: string; label: string; deliveredM3: number; sales: number; deposits: number }[]`. `label` is `dd/MM`. Numbers are for plotting only; tooltips and tables format the original strings.
  - `plantBars(plants: PlantRow[]): { name: string; value: number; display: string }[]`: largest first, Plants with 0 left out.
  - `methodBars(methods: MethodRow[]): { name: string; value: number; display: string; count: number }[]`: largest first, methods with 0 left out, `name` from `depositMethod.*` in `fr.json`.

**The four charts.** These specs come from the dataviz skill; follow them exactly.

| Title | Form | Colour | Notes |
|---|---|---|---|
| Livré par jour (m³) | `BarChart`, one column per day | single series, slot 1 (blue) | Only when the period has ≥ 2 days. Tooltip: date + "12,50 m³ · 9 chargements". |
| Ventes et encaissements par jour (DA) | `LineChart`, 2 series, **one y-axis** | Ventes TTC = slot 1 blue; Versements (tous modes) = slot 2 orange | Only when ≥ 2 days. 2 px lines, legend shown, crosshair tooltip with both values in DA, y-axis in DA with thousands separators. |
| Livré par centrale (m³) | `BarChart orientation="vertical"`, ranked largest first | single series, slot 1 | Only when ≥ 2 Plants have deliveries (otherwise the table says it all). |
| Versements par mode (DA) | `BarChart orientation="vertical"`, ranked largest first | single series, slot 1 | Tooltip: amount + number of deposits. Hidden when there were no deposits. |

**Colour tokens** (`viz.css`), validated with `scripts/validate_palette.js` against the reference surfaces. Every check passed in both modes, CVD ΔE ≥ 24:

| Token | Light | Dark |
|---|---|---|
| `--viz-series-1` (blue) | `#2a78d6` | `#3987e5` |
| `--viz-series-2` (orange) | `#eb6834` | `#d95926` |

- Declare the dark values under `[data-mantine-color-scheme="dark"]` (Mantine's own attribute) and pass `color="var(--viz-series-1)"` to the charts.
- Grid and axes use Mantine's default dimmed colours.
- Text never takes the series colour: titles, values and legends stay in the normal text colours.
- **Table view:** each chart card has a "Voir le tableau" toggle that swaps the chart for a `Table` of the same numbers, formatted with `formatDzd` or `… m³`.

- [ ] **Step 1: Failing tests.**
  - `charts.test.ts`:
    - `dailySeries` keeps day order and turns `"12.50"` into `12.5` with `label "18/11"`.
    - `plantBars` sorts largest first and drops zeros.
    - `methodBars` uses the French names ("Espèces", …) and drops zeros.
  - `DashboardCharts.test.tsx`, which checks rendering and the decisions around it, not recharts' SVG:
    - A 3-day response shows the four chart titles.
    - A 1-day response shows "Choisissez au moins 2 jours pour voir l'évolution" instead of the two daily charts.
    - One Plant with deliveries means no "Livré par centrale" chart.
    - No deposits means no "Versements par mode" chart.
    - Clicking "Voir le tableau" under "Livré par jour" shows a table row "18/11 · 12,50 m³".

- [ ] **Step 2: Run them to verify they fail.** `pnpm --filter web exec vitest run src/dashboard` → FAIL

- [ ] **Step 3: Install and implement.** Run `pnpm --filter web add @mantine/charts@7.17.8 recharts@2.15.3`, then `pnpm install` so the lockfile updates. Implement per the table above.

- [ ] **Step 4: Verify.** `pnpm --filter web typecheck && pnpm --filter web test && pnpm --filter web build` → all pass. Then open the page in the dev server, in light and dark mode, over a 7-day period. Check that no labels collide, the tooltips read correctly, and the page has no horizontal scroll at 1280 px or at phone width.

- [ ] **Step 5: Commit** `feat(web): dashboard charts`

### Task 5: Docs

**Files:** `docs/architecture/overview.md`, `README.md`

- [ ] **Step 1: Update the overview.**
  - §4 `dashboard` row: "Read-only aggregates for the Admin dashboard (`GET /api/dashboard`)".
  - Issue #22 item 9: the `imports` row is removed, and `customers` says it owns the CSV import (`customers/importing.py`).
  - §8: row 6 "Dashboard" stays.
  - New §6 bullet "**Dashboard figures**": the definitions from this plan's Global Constraints, in 5 short lines.
- [ ] **Step 2: Update the README.** "Pages by role": Admin gains "Tableau de bord (period figures per Plant, cash, debt, attention list; landing page)".
- [ ] **Step 3: Verify.** `pnpm test:api` and `pnpm --filter web test` → all pass.
- [ ] **Step 4: Commit** `docs: dashboard in overview and README; overview module table (#22)`
