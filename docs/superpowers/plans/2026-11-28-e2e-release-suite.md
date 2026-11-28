# End-to-End Release Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Playwright suite that drives every module through the real UI and the real HTTP API of the production Docker stack, run on releases only.

**Architecture:** A new workspace package `e2e/` holds Playwright specs. A script boots `compose.prod.yml` from the commit under test (Caddy on `https://localhost`, internal TLS), runs `oualimp seed`, and Playwright runs two projects against it: `api` (typed `openapi-fetch` client from `@oualimp/contracts`, no browser) and `ui` (Chromium, one saved session per role). Every spec creates its own Customers/Orders through API factories on top of the seed's Plants, staff, price lists and fleet, so specs are independent and can run in any order.

**Tech Stack:** `@playwright/test` 1.49.1, `openapi-fetch` (already in `@oualimp/contracts`), Docker Compose, GitHub Actions.

**Spec:** This plan carries its own spec (agreed in conversation, 2026-11-28):
- Scope: API **and** UI end-to-end, for every module (accounts, audit, cashdesk, concrete, customers, dashboard, fleet, gate, geo, identity, notifications, numbering, pricing) and the PWA/offline layer.
- Target: the production build (`compose.prod.yml`), not dev servers.
- Trigger: releases only — a push to the `prod` branch, a pushed `v*` tag, or a manual run. **Never on pull requests or `main` pushes.**

## Global Constraints

- The suite only ever runs against a throwaway stack: `COMPOSE_PROJECT_NAME=oualimp-e2e`, torn down with `down -v`. `stack.sh` refuses to start if that project name is not set to a value ending in `-e2e`.
- Base URL `https://localhost`; Playwright `ignoreHTTPSErrors: true`; Chromium launched with `--ignore-certificate-errors` (without it the service worker does not register on Caddy's internal certificate).
- Seeded accounts all use the password `password123` (`apps/api/src/oualimp/seed.py:44`). Usernames: `directeur` (admin), `manager`, `agent.bld`, `agent.orn`, `caissier1`, `caissier2`, `gardien.bld`, `gardien.orn`, `ancien.agent` (disabled).
- The UI is French: selectors use `getByRole`/`getByLabel` with the exact strings from `apps/web/src/i18n/fr.json`, imported (not copied) via a `t(key)` helper so a wording change breaks loudly. `data-testid` is added to the web app only where no role/label identifies the element; every one added is listed in its task.
- Money values are strings with two decimals (`"9000.00"`) in both directions; assertions compare strings, never floats.
- Dates use `Africa/Algiers` (Playwright `timezoneId: "Africa/Algiers"`, `TZ` for Node).
- No change to the existing `ci.yml` jobs.

## Review Focus

1. **Login lockout (423).** Many logins of the same user from parallel workers could lock the account. Logins happen once per role per run (`global-setup`), never per test; Task 2 adds a test that five failed logins of a throwaway user give 423 and do not lock seeded users.
2. **Cross-plant leakage.** `agent.orn` reading a BLD Order must get 403/404 through the API and see nothing in the UI list; Task 2 covers it for orders, customers' accounts and the cash queue.
3. **Money invariants across a full journey.** After pay → increase → reduce → refund, the Customer account balance equals the sum of its ledger lines and the cash closing preview equals the payments taken; Task 5 asserts both after the journey, not only per step.
4. **Stale PWA after deploy.** A second build with a different `GIT_SHA` must make an open page pick up the new build id; Task 12 asserts the service worker updates without a manual cache clear.
5. **Double submit.** Clicking "confirm payment" twice quickly must create one payment; Task 4 double-clicks and asserts one row in `GET /orders/{id}/payments`.

---

### Task 1: Package, stack script, smoke spec

**Files:**
- Create: `e2e/package.json`, `e2e/tsconfig.json`, `e2e/playwright.config.ts`, `e2e/stack.sh`, `e2e/.env.e2e`, `e2e/specs/smoke.api.spec.ts`, `e2e/specs/smoke.ui.spec.ts`, `e2e/.gitignore` (`test-results/`, `playwright-report/`, `.auth/`)
- Modify: `pnpm-workspace.yaml` (add `- e2e`), root `package.json` (scripts below)

**Interfaces:**
- Produces: `BASE_URL` env (default `https://localhost`); Playwright projects `setup` (testMatch `*.setup.ts`), `api` (testMatch `*.api.spec.ts`, depends on `setup`), `ui` (testMatch `*.ui.spec.ts`, depends on `setup`); root scripts `e2e:up`, `e2e`, `e2e:down`.

- [ ] **Step 1: `e2e/.env.e2e`** — `OUALIMP_DOMAIN=localhost`, `POSTGRES_PASSWORD=e2e-owner`, `APP_DB_PASSWORD=e2e-app`, `OUALIMP_COMPANY_NAME=OualiMP E2E`. Committed (throwaway values).
- [ ] **Step 2: `e2e/stack.sh up|down|seed`** — POSIX sh, `set -eu`. Guard: `case "$COMPOSE_PROJECT_NAME" in *-e2e) ;; *) exit 1;; esac`. `up`: `GIT_SHA=${GIT_SHA:-$(git rev-parse --short HEAD)} docker compose -f infrastructure/docker/compose.prod.yml --env-file e2e/.env.e2e up -d --build --wait`, then `sh infrastructure/docker/smoke.sh`, then `exec -T api oualimp seed`. `down`: `down -v`.
- [ ] **Step 3: root scripts** — `"e2e:up": "COMPOSE_PROJECT_NAME=oualimp-e2e sh e2e/stack.sh up"`, `"e2e": "pnpm --filter e2e test"`, `"e2e:down": "COMPOSE_PROJECT_NAME=oualimp-e2e sh e2e/stack.sh down"`. In `e2e/package.json`: `"test": "playwright test"`, `"test:ui": "playwright test --ui"`, `"report": "playwright show-report"`; deps `@playwright/test@1.49.1`, `@oualimp/contracts: workspace:*`.
- [ ] **Step 4: `playwright.config.ts`** — `fullyParallel: true`, `retries: 1` on CI else 0, `workers: 4`, `reporter: [["html", {open:"never"}], ["github"]]` on CI, `use: { baseURL, ignoreHTTPSErrors: true, locale: "fr-FR", timezoneId: "Africa/Algiers", trace: "retain-on-failure", screenshot: "only-on-failure", launchOptions: { args: ["--ignore-certificate-errors"] } }`.
- [ ] **Step 5: Write smoke specs**
  - `smoke.api.spec.ts` › `health answers with the database` — `GET /api/health` → 200, body `status === "ok"`.
  - `smoke.ui.spec.ts` › `login page renders` — `goto("/")` redirects to `/login`; heading `t("login.title")` visible.
- [ ] **Step 6: Run** `pnpm e2e:up && pnpm e2e` — Expected: 2 passed. Then `pnpm e2e:down`.
- [ ] **Step 7: Commit** `test(e2e): Playwright package and production-stack harness`

### Task 2: Auth, sessions, typed API client, permissions

**Files:**
- Create: `e2e/support/i18n.ts`, `e2e/support/api.ts`, `e2e/support/users.ts`, `e2e/support/fixtures.ts`, `e2e/specs/auth.setup.ts`, `e2e/specs/identity.api.spec.ts`, `e2e/specs/identity.ui.spec.ts`

**Interfaces:**
- Produces:
  - `t(key: string): string` — reads `apps/web/src/i18n/fr.json`, throws on a missing key.
  - `type RoleName = "admin" | "manager" | "agentBld" | "agentOrn" | "cashier" | "cashierBld" | "guardBld" | "guardOrn"`; `USERS: Record<RoleName, string>` (usernames from Global Constraints); `PASSWORD = "password123"`.
  - `apiAs(role: RoleName): Promise<Client<paths>>` — `openapi-fetch` client with `baseUrl: BASE_URL`, cookie from the saved session file `e2e/.auth/<role>.json`; Node `fetch` with `NODE_TLS_REJECT_UNAUTHORIZED=0` set in config for the api project only.
  - Playwright fixture `test` extended with `api: (role) => Promise<Client<paths>>` and `pageAs: (role) => Promise<Page>` (new context with `storageState: e2e/.auth/<role>.json`).
- `auth.setup.ts` logs in each role once through the UI login form and saves `storageState`; it is the only place logins happen for seeded users.

- [ ] **Step 1: Write failing tests**
  - identity.api › `login wrong password is 401` / `disabled user ancien.agent cannot log in` (401 or 423, assert exact code from the API) / `throwaway user is locked (423) after repeated failures` (admin creates `e2e.lock.<random>` via `POST /api/admin/users`, then fails login until 423; then `caissier1` session still answers `GET /api/auth/me` 200).
  - identity.api › `every non-admin role gets 403 on /api/admin/users` (loop over roles).
  - identity.api › `agent.orn cannot read a BLD order` — take any BLD order from `apiAs("agentBld").GET /api/orders`, then `agentOrn` `GET /api/orders/{id}` → 403 or 404.
  - identity.ui › `logout returns to login`; `cashier cannot open /admin/users` (redirected away, no users table); `guard home shows the gate` (URL `/gate`).
- [ ] **Step 2: Run** `pnpm e2e -- identity` — Expected: FAIL (support modules missing).
- [ ] **Step 3: Implement** the support files and `auth.setup.ts` per Interfaces.
- [ ] **Step 4: Run** `pnpm e2e -- identity` — Expected: PASS.
- [ ] **Step 5: Commit** `test(e2e): role sessions, typed API client, permission checks`

### Task 3: Data factories

**Files:**
- Create: `e2e/support/factories.ts`, `e2e/specs/factories.api.spec.ts`

**Interfaces:**
- Consumes: `apiAs`, `RoleName` (Task 2).
- Produces (all return the API response body typed from `paths`):
  - `uid(prefix: string): string` — `${prefix}-${Date.now().toString(36)}-${random4}`; used for every code/name so parallel specs never collide.
  - `plant(code: "BLD" | "ORN")` → the seeded Plant (cached).
  - `newCustomer(opts?: { plant?: "BLD"|"ORN"; walkIn?: boolean })` — created by `agentBld`/`agentOrn` via `POST /api/customers`.
  - `topUp(customerId, amount: string)` — cashier `POST /api/deposits`.
  - `newOrder(opts: { customerId; quantityM3: string; pump?: boolean; discountPct?: string; plant?: "BLD"|"ORN" })` — agent `POST /api/orders` with the first product of the current BLD price list (`GET /api/plants/{id}/price-list/current`).
  - `payOrder(orderId)` — cashier `GET /api/orders/{id}/payment` then `POST /api/orders/{id}/confirm-payment` with the amount it reports.
  - `exitTruck(orderId)` — guard `POST /api/gate/exits` with a seeded BLD vehicle and driver (`GET /api/fleet/vehicles`, `/api/fleet/drivers`).
  Request bodies follow the generated types in `packages/contracts/src/schema.d.ts`; a body that does not typecheck is the bug, not the type.
- [ ] **Step 1: Test** factories.api › `order created, paid and exited end to end` — chain the factories, then `GET /api/orders/{id}` status reflects the exit (exact status value from the schema enum).
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `test(e2e): API data factories`

### Task 4: Core journey in the UI — order → cash desk → gate → delivery note

**Files:**
- Create: `e2e/specs/journey.ui.spec.ts`

**Interfaces:** Consumes `pageAs`, `api`, `newCustomer`, `topUp` (Tasks 2–3).

- [ ] **Step 1: Write the spec** (one `test.describe.serial`):
  1. `agentBld` page: `/orders/new`, pick the customer by its `uid` name, product, quantity `8.00`, submit; capture the Order number shown.
  2. `cashier` page: `/cash` shows the Order in the queue; open it, confirm payment; receipt page `/cash/order-receipts/:id` shows the number and the amount.
  3. Double-submit check: on a second Order, double-click confirm → `api("cashier").GET /api/orders/{id}/payments` has exactly 1 row.
  4. `guardBld` page: `/gate`, record the exit for the Order (vehicle, driver, quantity).
  5. `agentBld` page: `/withdrawals/:id/note` shows the Delivery Note with the Order number and `8.00`.
  6. API cross-check: `GET /api/customers/{id}/account` balance moved by exactly the paid amount.
- [ ] **Step 2: Run** `pnpm e2e -- journey` — Expected: PASS (fails first only where selectors are missing; add `data-testid` to the web app only where needed and list them in the commit body).
- [ ] **Step 3: Commit** `test(e2e): order to delivery note journey`

### Task 5: Money flows (cashdesk + concrete + accounts) — API

**Files:** Create `e2e/specs/money.api.spec.ts`

- [ ] **Step 1: Write tests** (each on its own fresh Customer):
  - `increase is paid then only the last increase can be undone` (`POST /api/orders/{id}/adjustments`, `/api/order-increases/{id}/payments`, cancel the earlier one → 409).
  - `reduce creates a refund decision; credit puts it on the account` (`/reduce`, `/api/refund-decisions/{id}/credit`).
  - `reduce then cash refund is paid with a receipt` (`/refund-decisions/{id}/cash`, `/refunds/{id}/pay`, `/refunds/{id}/receipt` 200).
  - `spent top-up cannot be cancelled` (`topUp`, pay an order from the account, `POST /api/deposits/{id}/cancel` → 409).
  - `order cancel before payment` → status cancelled, no ledger line.
  - **Invariant** (Review Focus 3): after the above on one Customer, `account.balance` equals the sum of its ledger lines; `GET /api/cash-closings/preview` totals for `caissier1` include each payment taken in this test.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): money flows through the API`

### Task 6: Customers & accounts — UI

**Files:** Create `e2e/specs/customers.ui.spec.ts`

- [ ] **Step 1: Tests**: `agent creates a customer with a commune picked from the geo picker` (wilaya → commune, from `/api/geo/wilayas`); `walk-in customer order from /orders/new`; `cashier top-up shows on the customer page ledger` (`/cash/deposits/new` → `/customers/:id`); `customer edit (PATCH) persists after reload`.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): customers and accounts in the UI`

### Task 7: Approvals and overrides — UI + API

**Files:** Create `e2e/specs/approvals.ui.spec.ts`

- [ ] **Step 1: Tests**: `discount above agent ceiling (5%) needs manager` — agent sets 10% → order awaits approval; `manager` approves at `/admin/approvals`; API shows the discount applied. `override request refused by manager leaves order unpaid`. `agent discount field hidden when ceiling is 0` (admin sets ceiling via API in `beforeAll`, restores in `afterAll`; run `test.describe.serial` with `mode: "default"` and tag `@serial-ceilings` so no parallel spec depends on ceilings).
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): discount approvals and overrides`

### Task 8: Cash closing — UI

**Files:** Create `e2e/specs/closing.ui.spec.ts`

- [ ] **Step 1: Test** `cashierBld (caissier2) closes the day` — take two payments through factories as `caissier2`, `/cash/closing` preview shows their sum, submit, `/cash/closings` lists it; a second closing with nothing new is refused or empty (assert the exact API behaviour).
  Uses `caissier2` only, so no other spec's payments land in this closing; no other spec may use `cashierBld`.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): cash closing`

### Task 9: Fleet — UI + API

**Files:** Create `e2e/specs/fleet.ui.spec.ts`

- [ ] **Step 1: Tests**: create lessor, vehicle (capacity), driver at `/fleet/*`; `out-of-service vehicle is not offered at the gate` (API `out-of-service`, then the gate picker lacks it; `back-in-service` restores it); `/fleet/figures` lists the exit made through factories.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): fleet`

### Task 10: Admin, pricing, audit, numbering

**Files:** Create `e2e/specs/admin.ui.spec.ts`, `e2e/specs/audit.api.spec.ts`

- [ ] **Step 1: Tests**:
  - admin.ui › create a plant `uid("P")`; create a user and reset its password, then that user logs in (fresh context, not a seeded user); catalogue product + admixture; new price list valid today for the new plant appears in `/admin/price-lists` and `POST /api/orders/quote` uses it.
  - audit.api › `actions of this run appear in /api/audit` (filter by the plant created above); `audit chain verifies` — run `docker compose exec -T api oualimp audit-verify` from the test via `child_process.execFileSync`, exit code 0.
  - numbering (in audit.api) › two orders created back to back have consecutive numbers in the same yearly series.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): admin, pricing, audit chain, numbering`

### Task 11: Dashboard and notifications

**Files:** Create `e2e/specs/dashboard.ui.spec.ts`, `e2e/specs/notifications.api.spec.ts`

- [ ] **Step 1: Tests**: dashboard › `manager dashboard renders figures and charts without console errors` (collect `page.on("console")` errors → none); `today's volume increases after an exit` (read figure via API `GET /api/dashboard`, exit an order, figure grows by its quantity). notifications › `vapid-public-key` is 404/empty when push is off (stack has no keys — assert the actual contract); `PUT` then `DELETE /api/notifications/subscription` → 204, 204.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): dashboard and notifications`

### Task 12: PWA and offline

**Files:** Create `e2e/specs/pwa.ui.spec.ts`

- [ ] **Step 1: Tests**: `service worker registers and manifest is served` (`navigator.serviceWorker.ready` resolves; `/manifest.webmanifest` 200); `offline banner and cached dashboard` (`context.setOffline(true)`, reload, app shell renders and the offline notice from fr.json shows; back online, it clears); **stale build** (Review Focus 4) — tagged `@rebuild`, skipped unless `E2E_REBUILD=1`: rebuild caddy with `GIT_SHA=e2e-next`, the open page reports the new build id after the update prompt/auto-reload.
- [ ] **Step 2: Run** — PASS. **Step 3: Commit** `test(e2e): PWA and offline`

### Task 13: Release workflow and docs

**Files:**
- Create: `.github/workflows/e2e-release.yml`, `docs/adr/0006-end-to-end-release-suite.md`
- Modify: `README.md` (section "End-to-end tests": `pnpm e2e:up`, `pnpm e2e`, `pnpm --filter e2e test:ui`, `pnpm e2e:down`)

- [ ] **Step 1: Workflow** — `on: push: branches: [prod], tags: ["v*"]; workflow_dispatch: {}`. One job `e2e` on `ubuntu-latest`, `timeout-minutes: 40`, env `COMPOSE_PROJECT_NAME: oualimp-e2e`, `GIT_SHA: ${{ github.sha }}`. Steps: checkout, pnpm + node 22 (as in `ci.yml`), `pnpm install --frozen-lockfile`, `pnpm --filter e2e exec playwright install --with-deps chromium`, `pnpm e2e:up`, `E2E_REBUILD=1 pnpm e2e`, `if: always()` upload `e2e/playwright-report` and `e2e/test-results` (retention 14 days), `if: always()` `docker compose ... logs > e2e/stack.log` uploaded too, `if: always()` `pnpm e2e:down`.
- [ ] **Step 2: Check** the workflow is not triggered by PRs: `grep -n pull_request .github/workflows/e2e-release.yml` → no output.
- [ ] **Step 3: ADR 0006** — context (unit/integration exist, nothing crosses web↔API↔DB), decision (Playwright on the prod stack, releases only), consequences (bugs between PRs found at release time; release takes ~20 min longer; selectors tie tests to fr.json).
- [ ] **Step 4: Run** the workflow once with `gh workflow run e2e-release.yml --ref <branch>` — Expected: green, report artifact present.
- [ ] **Step 5: Commit** `ci: end-to-end suite on releases` + `docs: ADR 0006 end-to-end release suite`
