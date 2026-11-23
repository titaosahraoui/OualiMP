# Plan 9: UI/UX audit fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the findings of the 22 Nov 2026 UI/UX audit (overall 7.5/10) so each role finds its work faster and every screen speaks consistent French. Target: no lane below 8/10 on a re-audit.

**Architecture:** The work is almost all in `apps/web`, inside the existing pages, plus one shared date component and two small API changes: audit filters, and fuller audit payloads for fleet events. No new pages and no new modules. Every change keeps the existing patterns: MSW page tests through `renderApp`, i18n keys in `src/i18n/fr.json`, and API tests against the `oualimp_test` database.

**Tech Stack:** React 18 + Mantine 7.17, TanStack Query, i18next, Vitest + Testing Library + MSW; FastAPI + SQLAlchemy 2 + pytest.

**Spec:** the audit. Web version: https://claude.ai/artifact/Lgt4PZyjeF4p7rwxFCHKsG. In the vault: `Brain/Workflows.canvas`, with screenshots in `Brain/ux-audit/`, git-ignored. Finding numbers below (F1–F12) follow the audit's "Top fixes" list.

## Global Constraints

- UI copy is French and goes through `t()`. Every new key goes in `apps/web/src/i18n/fr.json`. No hard-coded French in components.
- Every quantity is shown with `formatM3`, every percentage with `formatPct`, and every amount with `formatDzd` (all in `src/format.ts`). None of them is ever printed raw.
- Date inputs display `JJ/MM/AAAA`, and the value passed around stays `YYYY-MM-DD`, Africa/Algiers calendar day. Every date input uses the new `DayInput` (Task 2).
- New dependencies, pinned exactly: `@mantine/dates@7.17.8` (same version as `@mantine/charts`) and `dayjs@1.11.13`. Nothing else.
- The audit log stays append-only. Changing what is recorded only affects events written from now on.
- After changing an API schema, run `pnpm gen:contracts`. CI fails if `packages/contracts` is out of date.
- Each task ends green on `pnpm --filter web test`, `pnpm --filter web typecheck`, and, when the API is touched, `pnpm test:api` + `uv run ruff check .`.

## Review Focus

1. **A Manager or Admin has no discount ceiling** (`discount_max_pct === null`). The order form must not flag any discount as over the ceiling. The test goes in Task 4.
2. **A Cashier with only one section in the menu.** Collapsing must not hide their only links: a role with one or two sections never collapses. The test goes in Task 3.
3. **A date typed by hand at the year boundary**, for example `31/12/2026` typed into the closing day. It must give `2026-12-31` exactly, without being shifted to the 30th by a UTC conversion. The test goes in Task 2.
4. **An order cancelled before confirmation, opened on its own page** (not only in the list). It shows "ANNULÉE" and the cancel reason, and has no manager actions. The test goes in Task 5.
5. **The home inbox when a count request fails.** The card shows "—" and a link, never a fake 0. The test goes in Task 8.

---

### Task 1: French number formatting everywhere (F3)

**Files:**
- Modify: `apps/web/src/orders/OrdersPage.tsx:81`, `orders/OrderPage.tsx:312`, `orders/WithdrawalsCard.tsx:180,244`, `withdrawals/DeliveryNotePage.tsx:76`, `cash/ConfirmationsPage.tsx:106`, `orders/OrderForm.tsx:229`, `fleet/VehiclesPage.tsx:97`, `fleet/FleetPicker.tsx:51`, `dashboard/DashboardPage.tsx:14` (replace the local helper with `formatM3`)
- Test: the existing `*.test.tsx` next to each page

**Interfaces:**
- Consumes: `formatM3(value: string | number): string` and `formatPct(value: string | number): string` from `src/format.ts`. Both already exist and are unchanged.

- [ ] **Step 1: Write the failing tests**
  - `OrdersPage.test.tsx` › `shows quantities with French decimals`: list fixture `quantity_m3: "5.00"` → `expect(screen.getByText("5,00 m³")).toBeInTheDocument()`.
  - `DeliveryNotePage.test.tsx` › `prints the quantity with French decimals`: `"8.00"` → `"8,00 m³"`.
  - `OrderForm.test.tsx` › `shows the discount ceiling with French decimals`: ceiling `"5.00"` → `getByText("Remise max : 5,00 %")`.
  - `ConfirmationsPage.test.tsx` › `shows the increase quantity with French decimals`: `"4.00"` → `"+4,00 m³"`.
  - `VehiclesPage.test.tsx` › `shows capacity with French decimals`: `capacity_m3: "8.50"` → `"8,50 m³"`.
- [ ] **Step 2: Run** `pnpm --filter web test -- OrdersPage DeliveryNotePage OrderForm ConfirmationsPage VehiclesPage`. Expected: the 5 new tests FAIL. They find `5.00 m³` and similar.
- [ ] **Step 3: Implement.** Replace each raw interpolation with `formatM3(...)`. The ceiling description takes `formatPct(ceiling.discount_max_pct)`: change the `orders.discountCeiling` key to `"Remise max : {{max}}"` so it doesn't print `%` twice. `OrderPage` Row: `formatM3(order.quantity_m3)`.
- [ ] **Step 4: Run** the full web suite. Expected: PASS. Update any existing assertion that pinned the old dot format.
- [ ] **Step 5: Commit** `fix(web): French decimals for every quantity and percentage (audit F3)`

### Task 2: French date input `DayInput` (F4)

**Files:**
- Create: `apps/web/src/ui/DayInput.tsx`, `apps/web/src/ui/DayInput.test.tsx`
- Modify: `apps/web/package.json` (deps), `src/App.tsx` (import `@mantine/dates/styles.css`, `DatesProvider` with `locale="fr"`, `import "dayjs/locale/fr"`), `dashboard/PeriodPicker.tsx` (its `DateField` becomes `DayInput`), `cash/ClosingPage.tsx:97`, `cash/ClosingsPage.tsx:29`, `cash/DepositsPage.tsx:113`, `admin/PriceListsPage.tsx:205`, `orders/PaperWithdrawalModal.tsx:98`
- Test: existing tests of those pages that type into a date field

**Interfaces:**
- Produces: `DayInput(props: { label: string; value: string; onChange: (day: string) => void; min?: string; max?: string; size?: MantineSize; required?: boolean; id?: string }): JSX.Element`. The `value`, `min`, `max` and the value passed to `onChange` are all `"YYYY-MM-DD"`. It shows `DD/MM/YYYY` and calls `onChange` only with a complete, valid day.

- [ ] **Step 1: Write the failing tests** in `DayInput.test.tsx`:
  - `shows the day in French order`: `value="2026-11-22"` → the input's displayed value is `22/11/2026`.
  - `reports a picked day as YYYY-MM-DD`: open the picker, click `15` → `onChange` called with `"2026-11-15"`.
  - `keeps the calendar day at the year end` (Review Focus 3): set `value="2026-12-31"`, then pick `31` in December 2026 → `onChange("2026-12-31")`.
  - `refuses days after max`: `max="2026-11-22"` → the `23` button is disabled.
- [ ] **Step 2: Run** `pnpm --filter web test -- DayInput`. Expected: FAIL (module not found).
- [ ] **Step 3: Install and implement.** `pnpm --filter web add @mantine/dates@7.17.8 dayjs@1.11.13`. `DayInput` wraps `DatePickerInput` with `valueFormat="DD/MM/YYYY"` and `clearable={false}`. Convert at the edge with `dayjs(value, "YYYY-MM-DD")` / `dayjs(d).format("YYYY-MM-DD")`. Never use `toISOString()`: it is the UTC shift that Review Focus 3 guards against. Then replace the six native inputs.
- [ ] **Step 4: Update the page tests** that typed `2026-11-21` into a native date input. They now go through the picker or the helper `pickDay(user, label, "2026-11-21")`, added to `src/test/render.tsx`. Run the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): French date picker for every day field (audit F4)`

### Task 3: Sidebar you can see whole, plus Closings for the Cashier (F1)

**Files:**
- Modify: `apps/web/src/layout/AppShell.tsx` (section rendering), `apps/web/src/layout/nav.ts` (cashier sections)
- Test: `apps/web/src/layout/AppShell.test.tsx`

**Interfaces:**
- Produces: `navSectionsFor(role)`, unchanged in signature. The cashier gets `CLOSINGS` after `CASH_CLOSING`.
- Produces: `useOpenSections(sections: NavSection[], activeTo: string | undefined): { isOpen(label: string): boolean; toggle(label: string): void }` in `layout/useOpenSections.ts`. It saves the open/closed state per user in localStorage under `oualimp.nav.<userId>`, wrapped in try/catch.

Behaviour: when a role has **3 or more labelled sections**, every labelled section becomes a collapsible header (chevron, `aria-expanded`). By default, the section that holds the active route is open, along with every section the user opened before. Untitled sections (Dashboard, Gate) are always visible. Roles with 1–2 labelled sections are never collapsible. The navbar `ScrollArea` gets `type="auto"`, so a scrollbar shows whenever the content overflows.

- [ ] **Step 1: Write the failing tests**
  - `admin sees every section header without scrolling`: `mockMe(ADMIN)` at `/admin/dashboard`. Buttons named "Ventes", "Trésorerie", "Usine", "Flotte" and "Administration" exist with `aria-expanded="false"`, and the link "Tableau de bord" is visible.
  - `opening a section shows its links`: click "Administration" → link "Utilisateurs" is visible and `aria-expanded="true"`.
  - `the section of the current page starts open`: ADMIN at `/admin/users` → "Administration" has `aria-expanded="true"`.
  - `cashier menu is not collapsible and lists Clôtures` (Review Focus 2): `mockMe(CASHIER)` → no element with `aria-expanded`; link "Clôtures" points to `/cash/closings`.
- [ ] **Step 2: Run** `pnpm --filter web test -- AppShell`. Expected: the 4 new tests FAIL.
- [ ] **Step 3: Implement** `useOpenSections`, render the collapsible headers in `AppShell.tsx` with Mantine `UnstyledButton` + `Collapse`, and add `CLOSINGS` to the cashier in `nav.ts`.
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `fix(web): collapsible menu sections so the admin menu fits; Closings for cashiers (audit F1)`

### Task 4: Discount over the ceiling flagged on the field; quote card never blank (F2)

**Files:**
- Modify: `apps/web/src/orders/OrderForm.tsx`, `apps/web/src/orders/QuoteCard.tsx`, `src/i18n/fr.json`
- Create: `apps/web/src/orders/ceiling.ts` (+ `ceiling.test.ts`)
- Test: `apps/web/src/orders/OrderForm.test.tsx`

**Interfaces:**
- Produces: `discountOverCeiling(discount: string | null, ceilingPct: string | null | undefined): boolean` in `orders/ceiling.ts`. It returns false when either value is null or undefined. It compares in hundredths (`Math.round(Number(x) * 100)`), never as floats.
- Produces: `QuoteCard` gets a new optional prop `hint?: string`, shown in dimmed text when `quote` is null and the card is not loading.

Behaviour: when `discountOverCeiling` is true, the Remise field shows the error `t("orders.discountAboveCeiling", { max: formatPct(ceiling) })` (copy: `"Au-dessus de votre remise maximale ({{max}})"`), `body` stays null (no quote request, submit disabled), and the top-of-page red banner does not show for this case. When the form is incomplete, QuoteCard shows the hint `t("orders.quoteHint")` = `"Le prix s'affiche dès que le client, le produit, la quantité et la destination sont saisis"`.

- [ ] **Step 1: Write the failing tests**
  - `ceiling.test.ts`: `discountOverCeiling("8.00","5.00") === true`; `("5.00","5.00") === false`; `("5.01","5.00") === true`; `("8.00", null) === false` (Review Focus 1); `(null,"5.00") === false`.
  - `OrderForm.test.tsx` › `flags a discount above the ceiling on the field`: fill the form, discount `8`, ceiling `"5.00"` → `getByText("Au-dessus de votre remise maximale (5,00 %)")`, submit disabled, the quote endpoint got no request with `discount_pct: "8.00"`, and no `role="alert"` with "dépasse".
  - `OrderForm.test.tsx` › `no ceiling means any discount is accepted`: ceiling `{ discount_max_pct: null }`, discount `40` → no field error, quote requested.
  - `OrderForm.test.tsx` › `explains the empty price card`: blank form → `getByText(/Le prix s'affiche dès que/)`.
- [ ] **Step 2: Run** `pnpm --filter web test -- OrderForm ceiling`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** `discountOverCeiling`, wire it into `OrderForm`'s `body` condition and the Remise field's `error`, and pass `hint` to `QuoteCard`.
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `fix(web): flag a discount above the ceiling on its field and keep the quote card explained (audit F2)`

### Task 5: Cancelled orders get their own badge (F12)

**Files:**
- Modify: `apps/web/src/orders/StatusBadge.tsx`, `orders/OrdersPage.tsx`, `orders/OrderPage.tsx`, `src/i18n/fr.json` (`orderStatus.cancelled`: `"Annulée"`)
- Test: `OrdersPage.test.tsx`, `OrderPage.test.tsx`

**Interfaces:**
- Produces: `type DisplayStatus = OrderStatus | "cancelled"` and `displayStatus(order: { status: OrderStatus; cancel_reason: string | null }): DisplayStatus` in `StatusBadge.tsx`. It returns `"cancelled"` when `status === "closed_early" && cancel_reason !== null`. The API keeps storing `closed_early` (see `concrete/orders.py:259`), and the web only changes the label. If the list item type has no `cancel_reason`, add it to the list schema in `concrete/schemas.py` and run `pnpm gen:contracts`.
- `StatusBadge` takes `status: DisplayStatus`. `cancelled` is shown in red.

- [ ] **Step 1: Write the failing tests**
  - `OrdersPage` › `labels an order cancelled before confirmation`: an item with `status: "closed_early", cancel_reason: "Client a reporté"` → `getByText("Annulée")` (Mantine uppercases badges with CSS; the DOM text is `Annulée`).
  - `OrderPage` › `a cancelled order shows its reason and no manager actions` (Review Focus 4): `mockMe(MANAGER)`, the same order → "Annulée" badge, the reason text is shown, and there is no button "Clôturer la commande", "Réduire la quantité" or "Nouveau bon".
- [ ] **Step 2: Run** the two test files. Expected: FAIL.
- [ ] **Step 3: Implement** `displayStatus` and use it in both pages. `OrderPage` shows `cancel_reason` under the details card when the status is cancelled.
- [ ] **Step 4: Run** the full web suite (and `pnpm test:api` if the schema changed). Expected: PASS.
- [ ] **Step 5: Commit** `fix(web): show cancelled orders as Annulée, not Clôturée (audit F12)`

### Task 6: Journal speaks French and names every object (F5, part 1)

**Files:**
- Modify: `apps/web/src/i18n/fr.json` (`audit.action.*`, `audit.item.*`), `apps/web/src/admin/AuditPage.tsx` (`itemLabel`), `apps/api/src/oualimp/modules/fleet/service.py` (audit payloads)
- Create: `apps/api/tests/audit/test_action_translations.py`
- Test: `apps/web/src/admin/AuditPage.test.tsx`, `apps/api/tests/fleet/test_registry.py`

**Interfaces:**
- Fleet audit `data` now always carries the object's name. Every `_audit(db, actor, "vehicle.<x>", "vehicle", ...)` call in `fleet/service.py` gets `{"plate": vehicle.plate, "label": vehicle.label}` merged into its payload. Every `driver.*` call carries `full_name` (`driver.deactivated` already does). Every `lessor.*` call carries `name`. Do this in `_audit`'s callers, not by changing `_audit`'s signature.
- Web `itemLabel` adds:

  | entity_type | label |
  |---|---|
  | `withdrawal` | `audit.item.withdrawal` = `"Bon {{number}}"` |
  | `adjustment` | `audit.item.adjustment` = `"Régularisation du bon {{number}}"` (from `withdrawal_number`) |
  | `vehicle` | `audit.item.vehicle` = `"Véhicule {{plate}}"`, or `audit.item.vehicleAny` = `"Véhicule"` for old events without a plate |
  | `driver` | `audit.item.driver` = `"Chauffeur {{name}}"` |
  | `lessor` | `audit.item.lessor` = `"Loueur {{name}}"` |

- New French labels for the 13 untranslated actions:

  | action | label |
  |---|---|
  | `adjustment.created` | Régularisation enregistrée |
  | `customer.imported` | Client importé |
  | `customers.imported` | Import de clients |
  | `driver.deactivated` | Chauffeur désactivé |
  | `lessor.deactivated` | Loueur désactivé |
  | `order.closed_early` | Commande clôturée avant terme |
  | `order.quantity_reduced` | Quantité réduite |
  | `override.voided` | Dérogation annulée |
  | `vehicle.back_in_service` | Véhicule remis en service |
  | `vehicle.deactivated` | Véhicule désactivé |
  | `vehicle.out_of_service` | Véhicule mis hors service |
  | `withdrawal.cancelled` | Bon annulé |
  | `withdrawal.paper_entered` | Bon papier saisi |

- [ ] **Step 1: Write the failing tests**
  - `test_action_translations.py` › `test_every_audit_action_has_a_french_label`: collect every `action="x.y"` literal and every `_audit(db, actor, "x.y"` call in `src/oualimp/modules/**/*.py` with a regex, load `apps/web/src/i18n/fr.json`, and assert each action is a key in `["audit"]["action"]`. On failure it lists the missing ones. This keeps the API and the web from drifting apart.
  - `test_registry.py` › `test_vehicle_audit_names_the_plate`: put a vehicle out of service → the latest `AuditEvent` has `data["plate"] == "10234-319-09"`.
  - `AuditPage.test.tsx` › `names withdrawals and vehicles in French`: events `withdrawal.paper_entered` (`data.number: "BLP-ORN-000001"`) and `vehicle.out_of_service` (`data.plate: "10236-317-09"`) → `getByText("Bon papier saisi")`, `getByText("Bon BLP-ORN-000001")`, `getByText("Véhicule mis hors service")`, `getByText("Véhicule 10236-317-09")`; no text matching `/^[a-z_]+\.[a-z_]+$/` anywhere in the table.
- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/audit/test_action_translations.py tests/fleet/test_registry.py -q` and `pnpm --filter web test -- AuditPage`. Expected: FAIL.
- [ ] **Step 3: Implement** the payload additions in `fleet/service.py`, the translations, and the `itemLabel` branches.
- [ ] **Step 4: Run** `pnpm test:api`, `uv run ruff check .`, and the web suite. Expected: PASS.
- [ ] **Step 5: Commit** `fix(audit): French label and named object for every Journal entry (audit F5)`

### Task 7: Journal filters (F5, part 2)

**Files:**
- Modify: `apps/api/src/oualimp/modules/audit/service.py:123` (`list_events`), `modules/audit/api.py:36` (query params), `apps/web/src/admin/AuditPage.tsx`, `packages/contracts` (regenerated)
- Test: `apps/api/tests/audit/test_audit_log.py`, `apps/web/src/admin/AuditPage.test.tsx`

**Interfaces:**
- Produces: `list_events(db, *, limit: int, before: int | None, actor: str | None = None, entity_type: str | None = None, day_from: date | None = None, day_to: date | None = None) -> tuple[list[AuditEvent], int | None]`. `actor` matches `actor_name` exactly. Days are Africa/Algiers calendar days, both inclusive. Convert the bounds with the helpers already in `oualimp.clock` (`algiers_day` and its neighbours), not with naive dates.
- HTTP: `GET /api/admin/audit?actor=&entity_type=&from=&to=&before=&limit=`, the same response shape.
- Web: a filter row above the table with Utilisateur (Select over `/api/admin/users` usernames), Élément (Select: Commande, Bon, Versement, Client, Véhicule, Chauffeur, Utilisateur, Tarif, Dérogation), and Du / Au (`DayInput` from Task 2). Changing a filter restarts the infinite query from the first page.

- [ ] **Step 1: Write the failing tests**
  - `test_list_events_filters_by_actor_and_type`: record 3 events (two by `manager`, one `order` and one `withdrawal`; one by `agent.bld`) → `list_events(..., actor="manager", entity_type="order")` returns exactly the manager's order event.
  - `test_list_events_filters_by_algiers_day`: an event at `2026-11-21T23:30:00Z`, which is 22 Nov 00:30 in Algiers → `day_from=day_to=date(2026,11,22)` includes it, and `date(2026,11,21)` excludes it.
  - `AuditPage` › `filters by user`: choose "manager" → the request has `actor=manager`, and only that user's rows render.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** the service filters, the API params, `pnpm gen:contracts`, and the filter row.
- [ ] **Step 4: Run** `pnpm test:api`, ruff, the web suite and typecheck. Expected: PASS, and `git diff packages/contracts` shows only the new params.
- [ ] **Step 5: Commit** `feat(audit): filter the Journal by user, object type and day (audit F5)`

### Task 8: Home becomes the role's to-do list (F6)

**Files:**
- Modify: `apps/web/src/home/HomePage.tsx`, `apps/web/src/orders/OrdersPage.tsx` (read the initial status from `?status=`), `src/i18n/fr.json`
- Create: `apps/web/src/home/TaskCard.tsx`
- Test: `apps/web/src/home/HomePage.test.tsx` (replace the health tests), `orders/OrdersPage.test.tsx`

**Interfaces:**
- Consumes: `useOrders(filters: OrderFilters)` (`orders/queries.ts:60`) and `useOrderIncreases({ status: "pending" })` (`orders/increaseQueries.ts:77`).
- Produces: `TaskCard(props: { label: string; count: number | null; to: string; tone?: "attention" | "neutral" }): JSX.Element`. A `count` of `null` renders `"—"` (Review Focus 5). The whole card is a link.
- `OrdersPage` initial `status` = `searchParams.get("status")` when it is a valid `OrderStatus`, else null.

Cards per role (counts come from the list length; the cap is `ORDERS_MAX`, and at the cap the card shows `"200+"`):

| Role | Cards |
|---|---|
| Commercial Agent | "Commandes à confirmer par la caisse" → `/orders?status=awaiting_confirmation`; "Commandes en cours de livraison" → `/orders?status=in_progress`; button "Nouvelle commande" |
| Cashier | "Commandes à confirmer" → `/cash/orders`; "Augmentations à confirmer" → `/cash/orders`; "Encaisser un versement" → `/cash/deposits/new` |
| Manager | the Agent's two cards, plus "Commandes internes à approuver" (`kind: "internal"`, `status: "awaiting_confirmation"`) → `/orders?status=awaiting_confirmation` |

The welcome line stays. The health badge goes away; when `/api/health` fails, a red `Alert` says `t("health.unreachable")`.

- [ ] **Step 1: Write the failing tests**
  - `cashier sees their queues with counts`: 3 awaiting orders and 1 pending increase → the links "Commandes à confirmer 3" and "Augmentations à confirmer 1" point to `/cash/orders`.
  - `agent cards link to filtered order lists`: the card href is `/orders?status=awaiting_confirmation`.
  - `a failed count shows a dash, not zero` (Review Focus 5): `/api/orders` → 500 → the card text contains "—" and not "0".
  - `no API status badge when healthy`: `queryByText("API : en ligne")` is null.
  - `OrdersPage` › `starts filtered by the status in the address`: `/orders?status=in_progress` → the request has `status=in_progress`.
- [ ] **Step 2: Run** `pnpm --filter web test -- HomePage OrdersPage`. Expected: FAIL.
- [ ] **Step 3: Implement** `TaskCard`, the role branches in `HomePage`, and the `?status=` read in `OrdersPage`.
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): home page lists each role's pending work (audit F6)`

### Task 9: Period pages open on the last 7 days and say clearly when they are empty (F7)

**Files:**
- Modify: `apps/web/src/dashboard/period.ts` (`periodFromSearch` default), `dashboard/PeriodPicker.tsx` (active preset), `fleet/FleetFiguresPage.tsx:90-124`
- Test: `dashboard/period.test.ts` (create if missing), `dashboard/DashboardPage.test.tsx`, `fleet/FleetFiguresPage.test.tsx`

**Interfaces:**
- `periodFromSearch(params, now)` returns `presetPeriod("last7", now)` when `from`/`to` are missing or malformed (was today).
- Produces: `matchingPreset(period: Period, now?: Date): Preset | null` in `period.ts`. `PeriodPicker` renders the matching preset button with `variant="filled"` and `aria-pressed="true"`.
- `FleetFiguresPage`: when `empty`, render only the totals and the empty message, without the four tables.
- The cash desk pages (`ClosingPage`, `DepositsPage`, `ClosingsPage`) keep today. They are about the current day by design.

- [ ] **Step 1: Write the failing tests**
  - `period.test.ts` › `defaults to the last 7 days`: `now = 2026-11-22T10:00Z`, empty params → `{ from: "2026-11-16", to: "2026-11-22" }`.
  - `period.test.ts` › `recognises a preset`: `matchingPreset({from:"2026-11-01",to:"2026-11-22"}, now) === "month"`; a custom range gives `null`.
  - `DashboardPage` › `marks the active preset`: button "7 derniers jours" has `aria-pressed="true"`.
  - `FleetFiguresPage` › `an empty period shows one message, no tables`: empty figures → `getByText("Aucun chargement sur la période")` and `queryAllByRole("table")` has length 0.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full web suite. Expected: PASS. Update dashboard tests that relied on the default being today.
- [ ] **Step 5: Commit** `fix(web): period pages default to the last 7 days; one empty state for fleet figures (audit F7)`

### Task 10: Order list as cards on phones (F8)

**Files:**
- Modify: `apps/web/src/orders/OrdersPage.tsx`
- Create: `apps/web/src/orders/OrderCardList.tsx`
- Test: `apps/web/src/orders/OrdersPage.test.tsx`

**Interfaces:**
- Produces: `OrderCardList(props: { orders: OrderListItem[] }): JSX.Element`. One card per order: the number as a link on one line (`white-space: nowrap`), `StatusBadge` on the right, then party · product · `formatM3` quantity · `formatDzd` total, then the date. `OrderListItem` is the element type of `useOrders(...).data`.
- `OrdersPage` uses `useMediaQuery("(max-width: 48em)")` from `@mantine/hooks`. When it matches, it renders `OrderCardList` instead of the table. The filters stack full width (`SimpleGrid cols={{ base: 1, sm: 3 }}`).

- [ ] **Step 1: Write the failing test** `shows orders as cards on a phone`: override `window.matchMedia` for this test so `(max-width: 48em)` matches → no `role="table"`; one `role="article"` per order containing its number link and "5,00 m³".
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): order list as cards on phones (audit F8)`

### Task 11: Gate results say when and what next (F9)

**Files:**
- Modify: `apps/web/src/gate/GatePage.tsx:44-49`, `src/i18n/fr.json`
- Test: `apps/web/src/gate/GatePage.test.tsx`

**Interfaces:**
- Consumes: `algiersDay`, `todayAlgiers`, `formatTime`, `formatDateTime` from `src/format.ts`.
- `gate.alreadyExited` stays `"Déjà sortie à {{time}}"` for today. A new key `gate.alreadyExitedOn` = `"Déjà sortie le {{date}} à {{time}}"` is used when `algiersDay(exited_at) !== todayAlgiers()`.
- New key `gate.notFoundHelp` = `"Vérifiez le numéro ou rescannez le code-barres. Si le bon reste introuvable, appelez le bureau commercial."`, shown under "Bon de livraison introuvable".

- [ ] **Step 1: Write the failing tests**
  - `a duplicate from another day shows the date`: system time `2026-11-22T10:00Z`, `exited_at: "2026-11-21T15:15:00Z"` → `getByText("Déjà sortie le 21/11/2026 à 16:15")`.
  - `a duplicate from today shows only the time`: `exited_at` today → `"Déjà sortie à …"`, unchanged.
  - `an unknown note says what to do`: 404 → `getByText(/rescannez le code-barres/)`.
- [ ] **Step 2: Run** `pnpm --filter web test -- GatePage`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `fix(web): gate shows the exit date and the next step (audit F9)`

### Task 12: Way back from detail pages; linked ledger lines (F10)

**Files:**
- Create: `apps/web/src/layout/BackLink.tsx`
- Modify: `orders/OrderPage.tsx`, `cash/ReceiptPage.tsx`, `withdrawals/DeliveryNotePage.tsx`, `customers/CustomerPage.tsx` (ledger "Pièce" column)
- Test: `OrderPage.test.tsx`, `ReceiptPage.test.tsx`, `DeliveryNotePage.test.tsx`, `CustomerPage.test.tsx`

**Interfaces:**
- Produces: `BackLink(props: { to: string; label: string }): JSX.Element`. It renders a small anchor with a left chevron above the page title and is hidden in print (`className="no-print"`, matching how the Print button is already hidden).

| Page | Back link |
|---|---|
| Order | "Commandes" → `/orders`, or "Commandes à confirmer" → `/cash/orders` for a Cashier |
| Receipt | "Versements" → `/cash/deposits` |
| Delivery Note | "Commande {{number}}" → `/orders/{order_id}` |

- Ledger: a "Pièce" that starts with `CMD-` links to the order (the ledger entry needs an `order_id`; if the account API does not return it, add `order_id: uuid | None` to the ledger entry schema and run `pnpm gen:contracts`). One that starts with `RC-` links to `/cash/receipts/{deposit_id}` the same way. An entry for a quantity increase gets the operation label "Augmentation" instead of "Commande", if the entry kind is distinguishable; check `accounts.EntryKind` before changing anything.

- [ ] **Step 1: Write the failing tests**: one per page, asserting the back link's name and href from the table above. `CustomerPage` › `ledger pieces link to their documents`: entry `CMD-BLD-2026-000004` → a link to `/orders/<id>`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pnpm test:api` (if the schema changed) and the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): back links on detail pages and linked ledger documents (audit F10)`

### Task 13: Vehicle rows: one visible action, the rest in a menu (F11)

**Files:**
- Modify: `apps/web/src/fleet/VehiclesPage.tsx`; the same pattern in `fleet/DriversPage.tsx` and `fleet/LessorsPage.tsx` if they repeat destructive links
- Test: `apps/web/src/fleet/VehiclesPage.test.tsx`

**Interfaces:**
- Each row keeps "Modifier" visible. "Mettre hors service" / "Remettre en service" and "Désactiver" / "Réactiver" move into a Mantine `Menu` opened by an `ActionIcon` labelled `t("fleet.moreActions", { label })` (`"Autres actions pour {{label}}"`). The confirm dialogs that exist today stay as they are.
- The list is sorted by plant code, then kind (mixer trucks before pumps), then label, in the web (`Array.prototype.toSorted` with `localeCompare("fr")`).

- [ ] **Step 1: Write the failing tests**
  - `row actions live in a menu`: no visible button "Désactiver" until the user clicks "Autres actions pour Toupie 01"; then the menu item "Mettre hors service" opens the existing reason dialog.
  - `vehicles are grouped by plant then kind`: the fixture's rows come out in the expected order (assert the plate column order).
- [ ] **Step 2: Run** `pnpm --filter web test -- VehiclesPage`. Expected: FAIL. Update existing tests that clicked the inline links.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full web suite. Expected: PASS.
- [ ] **Step 5: Commit** `fix(web): vehicle row actions in a menu, list grouped by plant (audit F11)`

### Task 14: Re-audit and close the loop

**Files:**
- Modify: `Brain/Workflows.canvas` (local vault), `README.md` "Pages by role" if menus changed (Closings for the Cashier, home to-do list)

- [ ] **Step 1: Run the whole CI set locally:** `pnpm test:api`, `cd apps/api && uv run ruff check .`, `pnpm --filter web test`, `pnpm --filter web typecheck`, `pnpm gen:contracts && git diff --exit-code packages/contracts`. Expected: all green, no contract diff.
- [ ] **Step 2: Re-capture** the audit screens with the seeded dev database (`uv run oualimp seed` on a fresh database), the same roles and the same 1440×900 / 390×844 sizes. Re-score each lane, update the canvas groups and the web artifact, and record the before → after scores in the canvas title card.
- [ ] **Step 3: Update `README.md`** "Pages by role" for the menu and home changes.
- [ ] **Step 4: Commit** `docs: README pages by role after the UX fixes`. The vault screenshots stay git-ignored.
