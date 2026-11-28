# Printed documents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One branded A5 print layout (style "A — Sobre et clair") for Receipts, Delivery Notes and a new Order sheet, printing a client copy and an archive copy in one click.

**Architecture:** Browser print (`window.print()` + print CSS), no PDF library. A small `apps/web/src/print/` kit (layout, boxes, table, totals, signatures, copies hook, one stylesheet) is shared by the three pages. The Order sheet reuses `GET /api/orders/{id}` and `GET /api/orders/{id}/withdrawals` and adds one read endpoint in the cashdesk module for what those lack (company name, customer phone/NIF, line amounts, paid / left to pay).

**Tech Stack:** FastAPI + SQLAlchemy + pytest (apps/api); React 18 + Mantine 7 + react-i18next + Vitest/RTL/msw (apps/web); `@oualimp/contracts` generated from OpenAPI.

**Spec:** `docs/superpowers/specs/2026-11-28-printed-documents-design.md`

## Global Constraints

- Format A5 portrait for all three documents; `@page { size: A5; margin: 8mm }` defined once, in `print/print.css` (delete the two `@page` rules in `cash/receipt.css` and `withdrawals/deliveryNote.css`: Vite bundles all CSS globally, so two rules fight).
- Colours: orange `#f5821f` (rule under header, box labels), charcoal `#32363d` (text, total bar with white text), greys for secondary text. White background, no large dark fills other than the total bar.
- Logo: `apps/web/src/assets/ouali-logo-fond-blanc.jpg` (commit it; it is untracked). No tagline under the company name. Company name comes from the API's `company_name`.
- Two copies per print: badge text exactly "EXEMPLAIRE CLIENT" and "EXEMPLAIRE ARCHIVE"; the archive copy starts on a new page. On screen only the client copy is shown.
- No legal mentions (RC, NIF of the company, NIS, AI, address). Customer NIF stays when the Customer has one (it is already printed today).
- No money computed in the browser (rule stated in `orders/QuoteCard.tsx`): every amount printed comes from the API as-is.
- Printed titles: Receipts keep their current titles (`receipt.title`, `receipt.orderTitle`, `receipt.refundTitle`); Delivery Note keeps "BON DE LIVRAISON"; Order sheet title is "COMMANDE".
- "ANNULÉ" stamp on cancelled Receipts / Delivery Notes, on both copies.
- All UI text through `i18n/fr.json`.

## Review Focus

1. **Printing with Ctrl+P / browser menu** instead of the button must still produce both copies → `usePrintCopies` also listens to `beforeprint`/`afterprint` (test in Task 2).
2. **Walk-in Customer or Internal payer without phone/NIF** → those lines are omitted, never printed as an empty label (tests in Tasks 3 and 5).
3. **Cancelled Withdrawals in the Order sheet's Livraisons table** → listed with status "Annulé", never counted; "Livré" is `OrderOut.exited_m3` and "Reste à livrer" is the API's `left_to_deliver_m3` (no subtraction in the browser) (tests in Tasks 1 and 5).
4. **Order with a discount and a pump** → the sheet's lines (béton, déplacement pompe, remise) add up exactly to `total_ht` because the API computes `concrete_ht` and `discount_ht` from the same figures (test in Task 1).
5. **Dark colour scheme on screen** → the document preview stays white paper with dark text (`.print-doc` sets its own `background:#fff; color:#32363d`), checked in Task 6.

---

### Task 1: API — Order sheet endpoint

**Files:**
- Modify: `apps/api/src/oualimp/modules/concrete/__init__.py` (export `get_order` from `concrete.orders` and `exited_m3` from `concrete.withdrawals`)
- Modify: `apps/api/src/oualimp/modules/cashdesk/schemas.py` (add `OrderSheetOut`)
- Modify: `apps/api/src/oualimp/modules/cashdesk/api.py` (route on `orders_router`)
- Test: `apps/api/tests/cashdesk/test_order_sheet.py`
- Regenerate: `packages/contracts/openapi.json` + generated types (`pnpm gen:contracts` from repo root)

**Interfaces:**
- Produces: `GET /api/orders/{order_id}/sheet` → `OrderSheetOut`, roles = `DESK` of cashdesk (same as `/payment`), 404 `order_not_found`, plant access as `get_order`.
  ```python
  class OrderSheetOut(BaseModel):
      company_name: str
      customer: ReceiptCustomer | None      # None for an Internal Order
      concrete_ht: Money | None             # round_cents(unit_price_ht * quantity_m3); None for Internal
      discount_ht: Money | None             # concrete_ht + pump_travel_ht - total_ht; None for Internal
      paid: Money | None                    # confirmations.amount_paid(db, order.id, None); None for Internal
      left_to_pay: Money | None             # max(0, total_ttc - paid); None for Internal
      left_to_deliver_m3: NonNegativeQuantity  # quantity_m3 - exited_m3 (floored at 0)
  ```
  `exited_m3` is not a column: use `concrete.withdrawals.exited_m3(db, order)`, exported from the `concrete` package next to `get_order` (ADR 0001: other modules import only the package).

- [ ] **Step 1: Write the failing tests** in `test_order_sheet.py` (use `concrete.helpers.make_order`, `confirmed_order`; `make_internal` / `pay` patterns from `test_internal_payments.py`):
  - `test_sheet_of_an_unpaid_sale`: `make_order` (total_ttc "23324.00") → sheet: `company_name` == app setting, `customer.display_name`/`phone`/`nif` equal the Customer's, `paid == "0.00"`, `left_to_pay == "23324.00"`, `left_to_deliver_m3 == "2.00"`, and `Decimal(concrete_ht) - Decimal(discount_ht) + Decimal(order.pump_travel_ht) == Decimal(order.total_ht)`.
  - `test_sheet_after_a_partial_payment`: cash payment of "10000.00" → `paid == "10000.00"`, `left_to_pay == "13324.00"`.
  - `test_sheet_lines_add_up_with_discount_and_pump`: order with `with_pump=True, collected=False, km=12, discount_pct="5.00"` (set a discount ceiling with `set_discount_ceiling` if needed) → `discount_ht != "0.00"` and `concrete_ht - discount_ht + pump_travel_ht == total_ht` exactly.
  - `test_sheet_of_an_internal_order`: `make_internal` → `customer is None` and `concrete_ht`, `discount_ht`, `paid`, `left_to_pay` all `None`.
  - `test_sheet_counts_only_exited_withdrawals`: `confirmed_order`, create a Withdrawal of "1.00", record its gate exit (as in `tests/gate`), create and cancel another of "0.50" → `left_to_deliver_m3 == "1.00"`.
  - `test_sheet_unknown_order_is_404` and `test_sheet_is_refused_to_a_gate_guard` (403).
- [ ] **Step 2: Run** `cd apps/api && uv run pytest tests/cashdesk/test_order_sheet.py -v` → FAIL (404 on the route).
- [ ] **Step 3: Implement** `order_sheet(order_id, request, db, me=DESK) -> OrderSheetOut` in `cashdesk/api.py` using `concrete.get_order`, `confirmations.amount_paid`, `round_cents`; company name from `request.app.state.settings.company_name`. A walk-in Customer is a Customer row, so `ReceiptCustomer(display_name, phone, nif)` as for receipts.
- [ ] **Step 4: Run** the new tests and `uv run pytest tests/test_architecture.py tests/test_openapi_export.py` → PASS.
- [ ] **Step 5: Regenerate contracts**: from repo root `pnpm gen:contracts`; `git diff --stat packages/contracts` shows `OrderSheetOut`.
- [ ] **Step 6: Commit** `feat(api): order sheet endpoint for the printed Order`.

### Task 2: Web — print kit

**Files:**
- Create: `apps/web/src/print/PrintDocument.tsx`, `apps/web/src/print/parts.tsx`, `apps/web/src/print/usePrintCopies.ts`, `apps/web/src/print/print.css`
- Add to git: `apps/web/src/assets/ouali-logo-fond-blanc.jpg`
- Test: `apps/web/src/print/PrintDocument.test.tsx`
- i18n: `print.copyClient` = "EXEMPLAIRE CLIENT", `print.copyArchive` = "EXEMPLAIRE ARCHIVE", `print.page` if used.

**Interfaces:**
- Produces:
  ```ts
  type Copy = "client" | "archive";
  // Screen: ["client"]. While printing: ["client", "archive"].
  // print(): flushSync to both copies, window.print(), back to ["client"] on afterprint (or right after print() returns).
  // Also switches on window "beforeprint" (flushSync) and back on "afterprint", so Ctrl+P prints both.
  function usePrintCopies(): { copies: Copy[]; print: () => void };

  function PrintDocument(props: {
    companyName: string;
    title: string;          // e.g. "REÇU DE PAIEMENT"
    number: string;
    at: string;             // ISO, shown with formatDateTime
    cancelled?: boolean;    // "ANNULÉ" stamp
    cancelledLabel?: string;
    copies: Copy[];
    children: React.ReactNode; // the body, rendered once per copy
  }): JSX.Element;
  // Renders one <section class="print-doc" data-copy=…> per copy: header (logo img alt="", company name,
  // title/number/date block), copy badge, children, footer (company name · number).

  function InfoBoxes(props: { children: React.ReactNode }): JSX.Element;            // 2-column grid
  function InfoBox(props: { label: string; lines: (string | null | undefined)[] }): JSX.Element; // drops empty lines
  function PrintTable(props: { head: { label: string; align?: "right" }[]; rows: React.ReactNode[][] }): JSX.Element;
  function Totals(props: { rows: { label: string; value: string; strong?: boolean; bar?: boolean }[] }): JSX.Element; // bar = charcoal total bar
  function Signatures(props: { labels: [string, string] }): JSX.Element;
  ```
- `print.css`: `@page { size: A5; margin: 8mm }`; `.print-doc` (white paper, `color:#32363d`, max-width 148mm on screen, border on screen only); `.print-doc + .print-doc { break-before: page }`; `@media print` hides `.mantine-AppShell-header`, `.mantine-AppShell-navbar`, `.no-print`, zeroes `.mantine-AppShell-main` padding, removes the screen border; `-webkit-print-color-adjust: exact; print-color-adjust: exact` so the orange rule and total bar print. Visual rules as the approved mockup `.superpowers/brainstorm/1228-1795862768/content/style-recu.html` (option A).

- [ ] **Step 1: Write the failing tests** (render a tiny harness component that uses `usePrintCopies` + `PrintDocument` inside `MantineProvider`/i18n as other unit tests do):
  - `shows only the client copy on screen`: one `EXEMPLAIRE CLIENT`, no `EXEMPLAIRE ARCHIVE`, logo `img` present.
  - `print() renders both copies before calling window.print`: spy `window.print` with an implementation that asserts `screen.getAllByText(/EXEMPLAIRE/)` has length 2 and the second is `EXEMPLAIRE ARCHIVE`; after it returns, back to one copy.
  - `Ctrl+P (beforeprint) shows both copies until afterprint`: `fireEvent(window, new Event("beforeprint"))` → 2 copies; `afterprint` → 1.
  - `InfoBox drops empty lines`: `lines={["Sarl Batir", null, ""]}` renders exactly one line element.
  - `cancelled shows the stamp on each copy` (during beforeprint: two "ANNULÉ").
- [ ] **Step 2: Run** `cd apps/web && pnpm vitest run src/print` → FAIL.
- [ ] **Step 3: Implement** the four files per the interfaces.
- [ ] **Step 4: Run** the tests → PASS; `pnpm typecheck` → no errors.
- [ ] **Step 5: Commit** `feat(web): shared print layout with client and archive copies`.

### Task 3: Web — Receipts on the print kit

**Files:**
- Modify: `apps/web/src/cash/ReceiptPage.tsx`; delete `apps/web/src/cash/receipt.css` (its print rules move to `print.css`; keep nothing it duplicates)
- Test: `apps/web/src/cash/ReceiptPage.test.tsx`

**Interfaces:**
- Consumes: Task 2 (`usePrintCopies`, `PrintDocument`, `InfoBoxes`, `InfoBox`, `PrintTable`, `Totals`, `Signatures`).

Layout (same data as today, nothing new fetched):
- Box "Client": display name, phone, NIF. Box "Paiement": method label, reference, bank, "Caissier : <name>".
- Table "Désignation | Montant": deposit → `receipt.title`-style line "Alimentation de compte"; order payment → "Commande <order_number>" (or "Augmentation de la commande <n>" when `is_increase`); refund → "Remboursement — commande <n>" with the reason under it.
- Totals: order payment → `Total commande TTC` = `charge_ttc`, bar `Montant payé` = `amount`, `Reste à payer` = `left_after`; deposit → bar `Montant` = `amount`; refund → bar `Montant remboursé` = `amount`.
- Signatures: `receipt.cashierSign` / `receipt.customerSign`. "Imprimer" button calls `print()` from `usePrintCopies`.

- [ ] **Step 1: Update tests**: keep every existing assertion that still describes content (texts are unique on screen since only one copy shows); change the print test to assert two copies at `window.print` time; add `an internal payer receipt has no phone or NIF line` (order receipt with `customer: {display_name: "Sarl Ouali", phone: null, nif: null}` → `queryByText("Téléphone")` and `queryByText("NIF")` are null) and `order receipt shows charge, paid bar and left to pay`.
- [ ] **Step 2: Run** `pnpm vitest run src/cash/ReceiptPage.test.tsx` → new tests FAIL.
- [ ] **Step 3: Rebuild** `ReceiptPage` on the kit (keep the three API calls, `BackLink`, `ShareButton`, `.no-print` toolbar).
- [ ] **Step 4: Run** the file's tests and `pnpm vitest run src/cash` → PASS.
- [ ] **Step 5: Commit** `feat(web): branded receipts`.

### Task 4: Web — Delivery Note on the print kit

**Files:**
- Modify: `apps/web/src/withdrawals/DeliveryNotePage.tsx`; delete `apps/web/src/withdrawals/deliveryNote.css`
- Test: `apps/web/src/withdrawals/DeliveryNotePage.test.tsx`

**Interfaces:**
- Consumes: Task 2; existing `Barcode`.

Layout: `PrintDocument` title `deliveryNote.title`, number, `created_at`, `cancelled` when `status === "cancelled"`. Under the header, centred `Barcode` of `number`. Box "Client" (or `deliveryNote.recipient` for internal): name, phone. Box "Livraison": plant "code — name", destination, mode (Livré / Enlèvement client), pump "Oui" when `with_pump`, truck, driver, "Commande N° <order_number>". Table "Produit | Quantité": product "code — name" (+ admixture "name dosage" on a second line), `formatM3(quantity_m3)`. Signatures driver / customer.

- [ ] **Step 1: Update tests**: existing content assertions kept; print test asserts two copies (and two barcodes) at print time; add `internal note shows the recipient box and no phone line`.
- [ ] **Step 2: Run** → new tests FAIL.
- [ ] **Step 3: Rebuild** the page on the kit (keep gate-guard back link logic, share button).
- [ ] **Step 4: Run** `pnpm vitest run src/withdrawals src/orders/WithdrawalsCard.test.tsx` → PASS.
- [ ] **Step 5: Commit** `feat(web): branded delivery note`.

### Task 5: Web — Order sheet page

**Files:**
- Create: `apps/web/src/orders/OrderSheetPage.tsx`, `apps/web/src/orders/OrderSheetPage.test.tsx`
- Modify: `apps/web/src/orders/queries.ts` (add `useOrderSheet(id)` → `GET /api/orders/{order_id}/sheet`, query key `[...ORDERS_KEY, id, "sheet"]`)
- Modify: `apps/web/src/App.tsx` (route `orders/:id/print` → `<OrderSheetPage />`, inside the existing `orders` RequireAuth)
- Modify: `apps/web/src/orders/OrderPage.tsx` (an "Imprimer" button/link to `/orders/:id/print` in the header group near line 275)
- i18n: `orderSheet.*` keys (title "COMMANDE", box labels, row labels, totals, "Livraisons", "Livré", "Reste à livrer", signatures "Le commercial" / "Le client").

**Interfaces:**
- Consumes: Task 1 `OrderSheetOut`; existing `useOrder(id)` (`OrderOut`), `useWithdrawals(id)` (`WithdrawalOut[]`); Task 2 kit.

Layout (`PrintDocument` title "COMMANDE", number, `created_at`; no cancelled stamp — a cancelled Order shows its status in the Livraison box):
- Box "Client": `sheet.customer` name/phone/NIF; for an Internal Order box label `deliveryNote.recipient` with `order.internal_recipient`.
- Box "Livraison": plant "code — name", destination, Livré / Enlèvement client, pump (with `pump_label` when set), status label.
- Sale price table "Désignation | Qté | P.U. HT | Montant HT":
  1. product "code — name" (+ admixture), `formatM3(quantity_m3)`, `unit_price_ht`, `sheet.concrete_ht`; under the designation a small grey detail from `order.prices` (no arithmetic): "Béton <product_m3>/m³ · Transport <km> km × <transport_km> · Adjuvant <admixture_m3>/m³ · Pompe <pump_m3>/m³", each part only when it applies (transport only when not collected, pump only with pump).
  2. when `with_pump`: "Déplacement pompe (<km> km)", —, —, `pump_travel_ht`.
  3. when `discount_pct` ≠ "0.00": "Remise <formatPct(discount_pct)>", —, —, `-` + `sheet.discount_ht`.
- Totals: Total HT, TVA <rate> %, bar Total TTC, then Payé, Reste à payer (strong).
- Internal Order: table "Désignation | Qté" only, no totals.
- "Livraisons" section only when `withdrawals.length > 0`: table "N° bon | Date | Camion | Qté | État" (status label: Imprimé / Sorti / Annulé; paper notes marked "papier"), then "Livré : formatM3(order.exited_m3)" and "Reste à livrer : formatM3(sheet.left_to_deliver_m3)".
- Signatures "Le commercial" / "Le client". Toolbar (`.no-print`): BackLink to `/orders/:id`, Imprimer button.

- [ ] **Step 1: Write the failing tests** (msw handlers for the three endpoints; fixtures typed from `components["schemas"]`):
  - `shows the sale sheet`: title "COMMANDE", number, customer name, the three amounts `concrete_ht`, `total_ttc`, `left_to_pay` formatted with `formatDzd`.
  - `shows pump travel and discount rows only when they apply`.
  - `internal order sheet has no prices`: no "P.U. HT", no "Total TTC", recipient shown.
  - `no deliveries table before the first withdrawal`; `lists deliveries with cancelled ones marked` (a cancelled withdrawal row shows "Annulé"; "Reste à livrer" shows the API value).
  - `prints two copies` (as in Task 2).
  - In `OrderPage.test.tsx`: `links to the printable order` → link/button "Imprimer" with href `/orders/<id>/print`.
- [ ] **Step 2: Run** `pnpm vitest run src/orders` → new tests FAIL.
- [ ] **Step 3: Implement** `useOrderSheet`, `OrderSheetPage`, route, OrderPage button.
- [ ] **Step 4: Run** `pnpm vitest run src/orders` and `pnpm typecheck` → PASS.
- [ ] **Step 5: Commit** `feat(web): printable order sheet`.

### Task 6: Look check in the real app and full suites

**Files:** none expected (fix-ups only, in the files of Tasks 2–5).

- [ ] **Step 1:** Start API + web (`run` skill / project dev commands), seed data, open a deposit receipt, an order-payment receipt, a delivery note, and an order sheet with a discount, a pump and 2+ withdrawals (one cancelled).
- [ ] **Step 2:** With Playwright, `emulateMedia({ media: "print" })` and save `page.pdf({ format: "A5" })` for each; check: 2 pages minimum, badges CLIENT then ARCHIVE, orange rule and total bar visible, logo sharp, nothing cut at the right edge, long destination wraps. Also take a screen screenshot in dark colour scheme: paper stays white.
- [ ] **Step 3:** Run `pnpm --filter web test`, `pnpm --filter web typecheck`, `pnpm test:api` → all PASS.
- [ ] **Step 4:** Commit any fix-ups `fix(web): print layout adjustments`.
