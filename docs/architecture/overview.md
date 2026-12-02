# OualiMP — Architecture Overview

Status: agreed 2026-11-18. Vocabulary: [GLOSSARY.md](../../GLOSSARY.md). Decisions: [docs/adr](../adr/).

## 1. Purpose and scope

OualiMP is the ERP of a public-works company that produces and sells construction materials (concrete, asphalt, gravel…) from several Plants to businesses and individuals. About 100 users company-wide.

**MVP (in scope)**
- Logins, roles, Plant access, role ceilings, audit log
- Plants, Price Lists, Customers
- Orders and Internal Orders (concrete)
- Cash desk (Caisse): Order Payments (cash, cheque, Account Debit, Internal), Account Top-ups (cash, cheque), Receipts, Overrides, Refund Decisions and Refunds, Cash Closing
- Withdrawals and Delivery Notes; gate exit scan
- Manager Adjustments
- Admin dashboard
- Installable web app (Add to Home Screen) with Notifications for the Admin ([ADR 0005](../adr/0005-web-push-notifications.md))
- Import of Customers + Opening Balances

**Out of MVP:** asphalt/gravel modules (the cash desk still takes their Account Top-ups), legal invoicing, industrial gateway, Arabic UI, mobile apps. The fleet is registered and reported on, not run: a dispatch board, the return-to-Plant scan, fuel and odometer tracking, maintenance and rental prices stay out.

## 2. Shape

A **modular monolith** on **one VPS** ([ADR 0001](../adr/0001-modular-monolith.md)).

```
               Internet (HTTPS)
                     │
              ┌──────▼──────┐
              │    Caddy    │  TLS, serves web build, proxies /api
              └──┬───────┬──┘
     static SPA  │       │ /api/*
        ┌────────▼──┐ ┌──▼──────────────┐      ┌────────────┐
        │  web      │ │  api (FastAPI)  │─────▶│ PostgreSQL │
        │ React SPA │ │  modular monolith│      └─────┬──────┘
        └───────────┘ └───┬─────────────┘            │ nightly dump
                          │ Web Push (HTTPS, outbound)  off-VPS backup (30 days)
                          ▼
                 push services (Apple, FCM, Mozilla)
```

| Concern | Choice |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (sync), Alembic, psycopg 3, pydantic v2 |
| Frontend | React + TypeScript (Vite), Mantine, TanStack Query, React Router, i18next (French) |
| Contracts | OpenAPI exported by FastAPI → `packages/contracts` (openapi-typescript + openapi-fetch) |
| Database | PostgreSQL 16 |
| Runtime | Docker Compose: `db`, `migrate` (one-shot, as the schema owner), `api`, `caddy` |
| Push | Web Push (VAPID) from the API through `pywebpush`, to `*.push.apple.com` and the FCM and Mozilla endpoints ([ADR 0005](../adr/0005-web-push-notifications.md)) |
| Auth | Personal accounts, server-side sessions in Postgres, HttpOnly cookie, 30 min idle timeout |

**The pilot runs elsewhere** ([ADR 0007](../adr/0007-pilot-hosting-on-free-managed-services.md)): until an exit trigger is hit, the web build is a free Render static site (`https://oualimp.onrender.com`) whose rewrite forwards `/api/*` to the API, a free Render web service built from the same image, and PostgreSQL is a free Neon project, all in Frankfurt. GitHub Actions migrates as the owner, then deploys (`deploy-pilot`, after CI passes on the `Prod` branch), and backs up (`backup-pilot`, `restore-check-pilot`). `render.yaml` copies Caddy's headers; the VPS above stays the target.

## 3. Repository layout

```
OualiMP/
├── apps/
│   ├── api/                      # FastAPI (uv project)
│   │   ├── src/oualimp/
│   │   │   ├── main.py           # app factory, router mounting
│   │   │   ├── config.py, db.py
│   │   │   └── modules/<module>/ # models, service, api, schemas
│   │   ├── alembic/
│   │   └── tests/
│   └── web/                      # React + Vite
├── packages/
│   └── contracts/                # generated OpenAPI types + client
├── infrastructure/docker/        # compose files, Caddyfile, Dockerfiles, backup script
├── docs/ (architecture, adr, superpowers/plans)
├── GLOSSARY.md
└── pnpm-workspace.yaml
```

Prisma, `packages/ui`, `packages/config`, `packages/logger` from the first sketch are dropped (YAGNI); add them only when a second app needs them.

## 4. Backend modules

Each module lives in `apps/api/src/oualimp/modules/<name>/`. **Rule:** a module imports another module only through that module's package (`from oualimp.modules.accounts import post_entry`), never its internal files, and never reads another module's tables. An architecture test enforces the import rule. **One exception:** `dashboard` only reads: it queries other modules' tables through their public models (`from oualimp.modules.concrete import Withdrawal`) to compute aggregates, and never writes or audits. **Second exception:** `oualimp/references.py` (shared, outside `modules/`) asks "does any record still hold this id?" so that a User, Vehicle, Driver or Lessor is hard-deleted only while unreferenced (issue #81). It reads only id columns, found in `Base.metadata`: foreign keys that are not `ON DELETE CASCADE`, plus FK-less columns each owning module tags `info=refers_to(<table>)` (who-did-it snapshots such as `created_by`, `actor_id`). A module adding such a column tags it; `tests/test_references.py` fails if a `*_by` / `actor_id` / `cashier_id` / `manager_id` column is left untagged.

| Module | Owns | Used by |
|---|---|---|
| `identity` | Users, roles, Plants, Plant access, sessions, role ceilings | all |
| `audit` | Append-only log of sensitive actions | all |
| `numbering` | Gapless yearly document numbers (`RC-…`, `BL-…`) | cashdesk, concrete |
| `customers` | Customers (business / individual), the CSV import of Customers + Opening Balances (`customers/importing.py`, `oualimp import-customers`) | cashdesk, concrete |
| `accounts` | Customer Account ledger ([ADR 0004](../adr/0004-order-payments-at-the-cash-desk.md)) | cashdesk, concrete |
| `cashdesk` | Account Top-ups (`deposit`), Order Payments, Receipts, Overrides and Override requests (À valider), Refund Decisions and Refunds, Cash Closing | — |
| `pricing` | Price Lists per Plant, Unit Price calculation, discount ceilings | concrete |
| `concrete` | Orders, Internal Orders, Withdrawals, Delivery Notes, Adjustments | gate, cashdesk |
| `gate` | Exit scan API, the day's Gate Exits (paged) and their count and volume; the Gate Exit transition itself (`record_gate_exit`) lives in `concrete` | — |
| `dashboard` | Read-only aggregates for the Admin dashboard (`GET /api/dashboard`) and the fleet figures (`GET /api/dashboard/fleet`, Manager + Admin) | — |
| `fleet` | Lessors, Vehicles, Drivers, Out of Service | concrete, dashboard |
| `notifications` | Push subscriptions; Web Push sent after commit to Admins ([ADR 0005](../adr/0005-web-push-notifications.md)) | cashdesk |

Roles: `commercial_agent`, `cashier`, `gate_guard`, `manager`, `admin`. One role per user; non-admins are limited to their assigned Plants.

## 5. Core data model (MVP)

```
plant(id, code, name, active)
app_user(id, username, full_name, password_hash, role, active) ─< user_plant >─ plant
role_ceiling(role, discount_max_pct)
audit_event(id, at, actor_id, action, entity_type, entity_id, data jsonb)
doc_counter(series, plant_code, year, last_value)

customer(id, kind[business|individual], name, company_name, phone, nif, rc, active, occasional)
account_entry(id, seq, customer_id, at, kind, amount, label, ref_type, ref_id, actor_id, actor_name, note)
      kind ∈ opening_balance | deposit | order_payment | order_charge | order_credit | adjustment | refund | reversal
      balance(customer) = Σ amount   (deposit, order_payment > 0; order_charge, refund < 0)
      seq = global identity giving a stable statement order; label = short text shown on the statement;
      actor_name = snapshot of the actor (no foreign key)

deposit(id, number RC-YYYY-NNNNNN, customer_id, method, amount, reference, bank, note, cashier_id, cashier_name, at,
        cancelled_at, cancelled_by, cancel_reason)
      method ∈ cash | cheque (new Account Top-ups); transfer | card | bank_deposit kept in history only
order_payment(id, number RC-…, order_id, increase_id?, order_number, customer_id | internal_recipient, method, amount,
        charge_ttc, left_after, reference, bank, cashier_id, cashier_name, at, cancelled_at, cancelled_by, cancel_reason)
      method ∈ cash | cheque | account_debit | internal; one RC series shared with deposit and refund
refund_decision(id, order_id, order_number, customer_id, source, ref_type, ref_id, label, amount, reason,
        status[pending|account_credit|cash_refund], created_by…, decided_by…)
      source ∈ reduction | close_early | cancellation | adjustment; pending ones are held (not available)
refund(id, decision_id, order_id, order_number, customer_id, amount, number RC-… (when paid), cashier_id, cashier_name,
        paid_at, created_at)
cash_closing(id, cashier_id, cashier_name, day, expected_cash, cash_top_ups, cash_order_payments, cash_refunds,
        cheque_count, cheque_total, counted_cash, difference, note, at)   unique(cashier_id, day)

product(id, code e.g. B25, name)  admixture(id, name, dosage)
price_list(id, plant_id, valid_from, created_by) ─< price_item(kind, ref_id, amount)   (immutable; several per Plant per day allowed, the newest created that day wins)
      kinds: product_m3 | admixture_m3 | transport_km | pump_m3 | pump_km

concrete_order(id, number CMD-<PLANT>-YYYY-NNNNNN, plant_id, customer_id | internal_recipient, kind[sale|internal],
      destination, km, product_id, admixture_id?, with_pump, collected, quantity_m3, price_list_id,
      copied prices: product_m3, admixture_m3, transport_km, pump_m3, pump_km, unit_price_ht, pump_travel_ht,
      discount_pct, vat_rate, total_ht, vat, total_ttc   (all null for an Internal Order),
      status, created_by, confirmed_by, confirmed_at, cancelled_by, cancel_reason, closed_at)
      status ∈ awaiting_payment | open | in_progress | completed | closed_early
withdrawal(id, number BL-<PLANT>-YYYY-NNNNNN, order_id, plant_id, quantity_m3, truck, driver,
      status[created|exited|cancelled], created_by_id, created_by_name, created_at,
      exited_at, exited_by_id, exited_by_name, cancelled_at, cancelled_by_id, cancelled_by_name, cancel_reason)
order_increase(id, order_id, quantity_m3, new_quantity_m3, amount_ttc,
      status[pending|confirmed|cancelled], requested_by_id, requested_by_name, requested_at,
      confirmed_by_id, confirmed_by_name, confirmed_at)
adjustment(id, order_id, withdrawal_id?, quantity_returned_m3, credit_amount, reason,
      manager_id, manager_name, created_at)
lessor(id, name unique case-insensitively, phone, active)
vehicle(id, kind[mixer_truck|pump], ownership[owned|rented], lessor_id?, plate, plate_key unique, label, capacity_m3?,
      home_plant_id, active, out_of_service_since?, out_of_service_reason?)
      rented ⇔ lessor_id set; mixer_truck ⇔ capacity_m3 set; plate_key = plate without spaces - . /, upper case
driver(id, full_name, phone, home_plant_id, lessor_id? (null = employee), active)
withdrawal.vehicle_id?, withdrawal.driver_id?, concrete_order.pump_vehicle_id?  (links; the text columns stay as snapshots)
override(id, order_id, customer_id, approved_by, reason, balance_at_grant, remainder, created_at, used_at, debt_after,
      expired_at)   used: debt_after set; voided: used_at only; expired: expired_at (Manager-granted before Admin-only)
      at most one unused per Order; consumed by the Order's confirmation; Admin only (ADR 0004)
override_request(id, order_id, increase_id?, customer_id, charge_ttc, paid, remainder,
      status[pending|approved|refused|voided], requested_by…, decided_by…, decision_reason, override_id?)
      at most one pending per Order; voided when the Order is confirmed, cancelled or closed
```

## 6. Key rules

**Pricing**
- `unit_price_ht = product_m3 + (collected ? 0 : km × transport_km) + admixture_m3 + (with_pump ? pump_m3 : 0)`
- `pump_travel_ht = with_pump ? km × pump_km : 0` — once per Order
- `total_ht = (unit_price_ht × quantity_m3 + pump_travel_ht) × (1 − discount_pct)`; `total_ttc = total_ht × 1.19`
- Prices are copied onto the Order; later Price List changes never affect it.
- Discount above the agent's ceiling requires a Manager.
- **Rounding:** every amount is rounded to the cent, half-up (not banker's), at each step where it is stored: `total_ht` first, then `vat = round(total_ht × 19 %)`, `total_ttc = total_ht + vat`. Example: 10.5 m³ at 11 900.00 + pump travel 1 200.00, 5 % → `total_ht` 119 842.50, VAT 22 770.08, `total_ttc` 142 612.58. The API, the stored Order and the web quote show the same cents.

**Money** ([ADR 0004](../adr/0004-order-payments-at-the-cash-desk.md), supersedes ADR 0002)
- Account Top-ups and cash/cheque Order Payments credit the Customer Account; entries are immutable; corrections are reversals.
- An Order (or increase) is confirmed by the Order Payment that brings its amount left to pay to zero: its `total_ttc` is charged in the same transaction. Money already on the account is used through an Account Debit payment (never above the available balance = balance − what is paid toward charges not yet confirmed − held, never below 0; an applied increase's payments count toward its Order once the Order is reopened). Invariants checked by a property-based test (`tests/test_money_invariants.py`): no Debt beyond what Overrides granted, and each Order's net ledger charge less what goes back from it equals its `total_ttc` once confirmed, 0 otherwise. With something left to pay, the only way to confirm is an Admin Override (`POST /orders/{id}/confirm-payment`, otherwise `override_required`); the rest becomes Debt. There is no Credit Limit.
- **Override (Admin only):** the Cashier requests one for what is left to pay (`POST /orders/{id}/override-requests`); the Admin approves or refuses it with a reason in the _À valider_ inbox (`/override-requests`), or grants one directly on the Order (`POST /orders/{id}/override`), which settles a pending request. The Override records the `remainder` it covers; the confirmation refuses a larger remainder (`override_too_small`). The Order's confirmation consumes it (recording `debt_after`) whether or not it was needed, so it never outlives that confirmation. Confirmation charges the stored `total_ttc`, never a recomputation. Request, approval, refusal and use are audited.
- **Quantity changes:**
  - Increase from $Q$ to $Q + \Delta Q$: additional charge is `quote(Q + \Delta Q) - quote(Q)` evaluated using the order's copied prices and discount. It is always that difference of two rounded quotes, never a price of $\Delta Q$ alone: rounding makes prices slightly non-linear, and only differences of quotes add up exactly to the Order's total. Paid at the cash desk like an Order (or approved by a Manager for internal orders).
  - An increase may not take the Order past 9 999.99 m³ (`quantity_too_large`). Cancelling a pending increase voids any unused Override granted for it, and holds what was already paid toward it in a Refund Decision.
  - Reduction or early close to $Q_{new}$: holds `quote(Q_{old}) - quote(Q_{new})` in a Refund Decision, where $Q_{new}$ is the withdrawn volume (early close) or the reduced volume (reduction). The Admin then credits it to the account (an `order_credit` entry) or has the Cashier pay it out as a cash Refund. Pricing is linear in quantity, so this is never negative; a reprice that would raise the total is refused (`reprice_increased_total`).
  - Early close with nothing withdrawn credits the whole `total_ttc` and sets the Order's `total_ht`, `vat`, `total_ttc` and `pump_travel_ht` to 0. `quantity_m3` keeps the ordered volume (it must stay > 0); `withdrawn = 0` shows what was delivered.
- **Adjustment credits:** returned quantity goes back to the Order (re-delivered, or credited by a reduction or an early close). A credit covers only concrete the Customer keeps, so the sum of an Order's Adjustment credits never exceeds `quote(withdrawn)` after the Adjustment (`credit_too_large`). This keeps total refunds (order credits + Adjustment credits) within what was charged.
- **Withdrawn** = Σ non-cancelled Withdrawals − Σ returned Adjustment quantities, computed the same way for the order page and the order list (`withdrawn_m3_many`).
- Cash Closing expects cash Top-ups + cash Order Payments − cash Refunds paid; cheques (Top-ups and Order Payments) are listed apart. Account Debit and Internal payments move no money.
- **Cancelling an Order Payment** (by reversal, never an edit): the Cashier only the same day, before their Cash Closing, while the charge is unpaid; otherwise an Admin. A confirmed Order without Withdrawals goes back to _Awaiting payment_ and every charge posted on it is reversed (applied increases fold back into it); a payment of an applied increase reopens only that increase, and only the last one applied (`increase_not_last`): taking it off returns the Order exactly to the quote it had before, whereas taking an earlier one off would reprice it to a quantity it was never quoted at, a cent away from what the ledger charged. Refused with Withdrawals (`order_has_withdrawals`), a pending increase (`increase_pending`) or a Refund Decision on the Order (`charge_not_reopenable`).
- **Cancelling an Account Top-up** (by reversal): only while its money is still free, i.e. the balance once it is taken off still covers what is paid toward unconfirmed charges and what is held, without going into Debt; otherwise `top_up_in_use`. Money that paid a confirmed charge (through an Account Debit) or went against a Debt is spent. An Admin may still cancel one that went against a Debt, as long as the balance does not end below what it was just before the top-up, and the free money (balance less what is paid toward unconfirmed charges and what is held) does not end below that Debt either: the Customer is back to the Debt they had, never a new one, and money committed to an Order or held for the Customer (a Refund Decision, a queued cash Refund) is never taken back (issue #101).
- **Refund Decisions:** money going back (reduction, early close, cancellation of a paid Order or increase, Adjustment credit) is held, neither usable nor paid out, until an Admin chooses account credit or cash Refund.
- **Fleet figures** (`GET /api/dashboard/fleet`, Manager + Admin): per Vehicle, Driver, Pump and Lessor over the exited Delivered Withdrawals of the period. They use each Vehicle's *current* Lessor and Ownership and each Order's *current* Pump, not the values at load time. A Lessor is listed only when it has activity in the period. The Order creation form has no Pump picker: the Pump is set on the Order page, also while the Order awaits confirmation.
- **Dashboard figures** (Admin, `GET /api/dashboard?from=&to=`, Algiers days, both inclusive, at most 366):
  - Delivered = exited Withdrawals by exit time (paper ones included, Adjustments not subtracted).
  - Sales TTC = −Σ `order_charge`; Credits = Σ `order_credit` + `adjustment`, by entry time.
  - Money received (`deposits_*`, `cash_collected`) = live (not cancelled) Account Top-ups and cash/cheque Order Payments by time, per method; company-wide (no Plant).
  - Per Plant: delivered, loads, Orders confirmed, sales; one row per day of the period for the charts.
  - As of now, whatever the period: total Debt, the largest debts (at most 20), Orders awaiting payment, pending increases, unexited Withdrawals.

**Concrete flow**
```
Agent: create Order ──▶ Cashier: Order Payment(s), last one confirms ──▶ Agent: Withdrawal (≤ remaining) + print BL
                                                                        │
                                                Gate Guard: scan BL ──▶ Exited = delivered
```
- Internal Orders (e.g. Sarl Ouali): no price, no account; they wait in the cash desk queue and the Cashier confirms them with an Internal Order Payment (amount 0, no ledger entry, but a Receipt). Their quantity increases are still approved by a Manager.
- A Withdrawal never touches money. Second scan of the same BL is refused ("already exited at hh:mm").
- Cancelled Withdrawal returns quantity; its number stays, marked cancelled.
- Problems after exit → Manager Adjustment (quantity returned and/or credit amount) with mandatory reason.
- **Paper Delivery Notes** (outage fallback): pre-printed booklets numbered `BLP-<PLANT>-NNNNNN` (no year, not from `next_number`). After the outage the Agent or Manager enters each one on its Order with the exit time written by the Gate Guard (not in the future, at most 30 days old, not before the Order's confirmation). It becomes a Withdrawal created already `exited` with `paper = true`, under the same remaining-quantity rule (a larger load needs a confirmed increase first). Orders, Account Top-ups and Order Payments are never taken on paper. Procedure: [runbook §7](../ops/runbook.md).

**Documents:** A5 PDF printed from the browser; BL carries a Code128 barcode of its number. Numbers are gapless: `RC-YYYY-NNNNNN` (company-wide), `BL-<PLANT>-YYYY-NNNNNN` (per Plant).

## 7. Cross-cutting

- **Lock order** (to avoid deadlocks, always acquired in this order): Cashier (`lock_cashier`) → Order row (concrete's `lock_order`, reached from other modules only through concrete operations such as the pending charge `open_charge`) → Withdrawal row → Customer account (`lock_account`) → document number counter (`next_number`) → audit. Never lock an Order after an account.
- **Audit:** Override requests, approvals, refusals and uses, discounts beyond ceiling, Adjustments, cancellations, user/role changes, Vehicle put out of service / back in service, Vehicle / Driver / Lessor deactivation.
- **Fleet rows are read without locks:** a Withdrawal reads its Vehicle and Driver (active, Out of Service, capacity) without locking them, so a truck put Out of Service at the same moment may still be picked once.
- **Errors:** API returns `{"detail": "<snake_case_code>"}`; French text lives only in the web i18n files. Services raise their module's error class, a subclass of `oualimp.errors.DomainError` that declares the HTTP status of its own codes (`STATUS`; undeclared codes answer 422). One handler registered in `main.create_app` turns any domain error into the response: routes do not catch domain errors, and an error surfaced through another module's endpoint keeps its code and status.
- **Logging:** standard-library `logging`, one JSON object per line on stdout (`oualimp/logs.py`; level `OUALIMP_LOG_LEVEL`, default `INFO`). Every request gets an ID — the incoming `X-Request-ID` if it is short and safe, otherwise a new one — echoed in the response and attached to every line logged while it runs. One `request` line per request (method, path, status, duration; successful `/api/health*` checks are not logged); an unhandled error logs `unhandled_error` with its traceback and answers 500 `internal_error`. Bodies, query strings, headers and cookies are never logged, so passwords and session cookies stay out of the logs.
- **Time:** stored UTC (`timestamptz`), displayed in `Africa/Algiers`. Money: `numeric(14,2)` DZD.
- **Database roles:** migrations run as the schema owner (`oualimp`), in the one-shot `migrate` service, the only container besides `db` given the owner password; the application connects as the non-owner role `oualimp_app`, which cannot alter tables, disable triggers or truncate, and has no UPDATE/DELETE on append-only tables ([ADR 0003](../adr/0003-audit-trail-tamper-evidence.md)). On the pilot ([ADR 0007](../adr/0007-pilot-hosting-on-free-managed-services.md)) the owner password is a GitHub secret used only by the *deploy-pilot* (migrations) and *backup-pilot* (`pg_dump`) jobs, never by Render.
- **Health:** `GET /api/health/live` answers as long as the process runs; `GET /api/health` also runs `select 1` on the request's database session (as `oualimp_app` in production) and answers 503 `database_unavailable` when it fails. The compose healthcheck uses `/api/health` (healthy = ready to serve); `smoke.sh` checks both.
- **Security:** HTTPS only, argon2 password hashing, SameSite=Strict cookie, login lock after 5 failures for 15 min. Passwords: 10 characters minimum and not on the bundled list of common leaked passwords (`identity/common_passwords.txt`, checked offline; `password_common`). Rate limits (`oualimp/ratelimit.py`, in memory, 429 `rate_limited`): login 10/min per client IP, then 600 reads and 120 writes per minute per session, with a per-IP ceiling of 10× those so a made-up cookie buys nothing; `/api/health*` and logout are never limited. The limits are settings (`OUALIMP_RATE_LIMIT_*`); the e2e stack raises them. The client IP is the one Caddy saw: uvicorn trusts `X-Forwarded-For` (`--forwarded-allow-ips='*'`, safe because only Caddy reaches the API), and Caddy replaces any `X-Forwarded-For` the client sends. Do not configure Caddy `trusted_proxies` without revisiting this, or the login throttle can be spoofed. On the pilot the API is reachable by anyone, and Cloudflare in front of Render passes a client's own `X-Forwarded-For` entries through (measured: with `*`, a forged entry bypassed the login throttle). There `FORWARDED_ALLOW_IPS` (`render.yaml`) lists the proxies — Render's internal `10.x`, Cloudflare's ranges and Render's rewrite proxy — so uvicorn walks the header from the right and keys on the first untrusted address, the one Cloudflare appended (`tests/test_client_ip.py`, with headers recorded on Render). The entrypoint's default stays `*` for the VPS. Origin check (`oualimp/origincheck.py`): a POST/PUT/PATCH/DELETE under `/api` whose `Origin` host differs from the request's `Host` (or is `null`) gets 403 `origin_forbidden`; no `Origin` passes; origins in `OUALIMP_ALLOWED_ORIGINS` (empty on the VPS) pass too, for the pilot's rewriting proxy, which sends the API's own `Host`. Caddy sends `Content-Security-Policy-Report-Only` (scripts from `'self'` only; styles also inline for Mantine; no framing) and a `Permissions-Policy` turning off camera, microphone, geolocation, payment and USB. Every e2e UI test fails on a CSP violation (`e2e/support/fixtures.ts`); once a release runs clean, the header switches to the enforcing `Content-Security-Policy`. API surface (issue #93): production serves no `/docs`, `/redoc` or `/openapi.json` (`OUALIMP_API_DOCS=false` in `compose.prod.yml`; `pnpm gen:contracts` builds the schema in-process and is unaffected), and request bodies over 1 MB get 413 `request_too_large`: from Caddy on `/api/*`, and from the API itself (`oualimp/bodylimit.py`, `OUALIMP_MAX_BODY_BYTES`), which is the only cap on the pilot. Any upload through the web app goes through a design review first (size, MIME sniffing, storage). Supply chain (issue #94): Dependabot opens weekly updates for Python (uv), npm and GitHub Actions; CI fails on any known advisory in the API's dependencies (`pip-audit`), on a high or critical one in what the web app ships (`pnpm audit --prod --audit-level high`; dev-only tools are left to Dependabot; dated ignores in `pnpm-workspace.yaml`), and on a leaked secret (`gitleaks`, every push, `.github/workflows/secrets.yml`; allowlist in `.gitleaks.toml`, false positives in `.gitleaksignore`).
- **Backups:** `infrastructure/ops/backup.sh` (cron, nightly) records the audit head then runs `pg_dump -Fc`, keeps 30 days locally and copies off the VPS with rclone (`BACKUP_REMOTE`, 30 days); `restore-check.sh` (monthly) restores into a throw-away database, checks that the recorded audit event is there and re-verifies the whole hash chain (`oualimp audit-verify --database-url`). On the pilot, `backup-pilot.sh` and `restore-check-pilot.sh` do the same from GitHub Actions, the dump and audit head encrypted with `age` and kept 30 days as workflow artifacts. See the [runbook](../ops/runbook.md) (§9 for the pilot).
- **Connectivity:** Plants use internet + 4G backup router; outage fallback is pre-printed paper BLs entered afterwards.

## 8. Delivery roadmap

Each plan ships working, testable software and is written when the previous one is done (its interfaces shape the next).

| Plan | Delivers |
|---|---|
| 1. Foundation | Monorepo, dev/prod Docker, DB + migrations, identity (users, roles, Plants, sessions, ceilings), audit, web shell with login and admin pages |
| 2. Customers & cash desk | Customers, ledger, numbering, Deposits + Receipts, Cash Closing |
| 3. Pricing & Orders | Products, Admixtures, Price Lists, Orders, Internal Orders, Payment Confirmation, Overrides |
| 4. Withdrawals & gate | Withdrawals, Delivery Notes with barcode, gate scan screen, cancellations, Adjustments |
| 5. Go-live | Customer + Opening Balance import (`oualimp import-customers`), paper Delivery Notes, backups and restore check, operations runbook |
| 6. Dashboard | Admin dashboard |
| 8. Fleet | Lessors, Vehicles, Drivers, Out of Service, pickers on Withdrawals, Pump on Order, fleet figures |
