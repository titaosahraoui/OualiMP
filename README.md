# OualiMP

ERP for a public-works materials company — concrete sales and the company cash desk first.
Architecture: [docs/architecture/overview.md](docs/architecture/overview.md) · Vocabulary: [GLOSSARY.md](GLOSSARY.md)

## Prerequisites

- Docker Desktop (with Compose)
- Python 3.13 + [uv](https://docs.astral.sh/uv/)
- Node 22 + pnpm 11

## Development

```bash
pnpm dev:db          # PostgreSQL 16 on localhost:55432 (databases: oualimp, oualimp_test)
pnpm install         # web + contracts dependencies

cd apps/api
uv sync
uv run alembic upgrade head
uv run uvicorn oualimp.main:create_app --factory --reload   # http://localhost:8000/api/health

pnpm --filter web dev   # http://localhost:5173 (proxies /api to :8000)
```

Tests:

```bash
pnpm test:api            # API tests against the oualimp_test database
pnpm --filter web test   # web tests
pnpm gen:contracts       # regenerate TypeScript API types after changing the API
cd apps/api && uv run ruff check .   # lint the API
```

CI (`.github/workflows/ci.yml`, on every push to `main` and every pull request) runs the same checks: ruff and the API tests against a PostgreSQL 16 service, the web tests and type check, and `pnpm gen:contracts` must leave `packages/contracts` unchanged.

The dev database listens on **55432** so it does not clash with locally installed PostgreSQL servers (5432–5434).

### End-to-end tests

Playwright drives every module through the real UI and API of the production stack (ADR 0006). Needs Docker and ports 80/443 free.

```bash
pnpm --filter e2e exec playwright install chromium   # once
pnpm e2e:up                 # build compose.prod.yml as a throwaway stack (oualimp-e2e), smoke-test, seed
pnpm e2e                    # the whole suite (pnpm e2e journey runs one spec; Playwright flags go straight after)
pnpm --filter e2e test:ui   # Playwright's UI mode
pnpm e2e:down               # tear the stack down, volumes included
```

`E2E_REBUILD=1 pnpm e2e --grep @rebuild --workers 1` rebuilds the web container to check that an open page picks up a new build; run it alone, as it restarts Caddy. The scripts need `sh` on PATH (Git Bash on Windows), and `pnpm e2e:up` expects a stack that is down (`AlreadySeeded` otherwise). CI runs the suite only on releases (`.github/workflows/e2e-release.yml`: a push to `prod`, a `v*` tag, or a manual run).

## Production (single VPS)

The stack is PostgreSQL + API + Caddy (TLS, serves the web build, proxies `/api`). On every `up`, a one-shot `migrate` service applies the migrations as the database owner and exits before the API starts; the API itself connects as the non-owner role `oualimp_app` (password `APP_DB_PASSWORD`), which cannot alter tables, disable triggers or truncate (ADR 0003).

```bash
cp infrastructure/docker/.env.example infrastructure/docker/.env   # set OUALIMP_DOMAIN, POSTGRES_PASSWORD and APP_DB_PASSWORD
export GIT_SHA=$(git rev-parse --short HEAD)   # required: the web build id
docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build --wait
sh infrastructure/docker/smoke.sh https://<your-domain>   # checks the API (process and database) and the web app over HTTPS
```

`.env` variables: `OUALIMP_DOMAIN` (public domain), `POSTGRES_PASSWORD` (database owner, given only to the database and the `migrate` service), `APP_DB_PASSWORD` (password of the `oualimp_app` role the API runs as), `OUALIMP_COMPANY_NAME` (optional; printed on Receipts, default `OualiMP`), `OUALIMP_LOG_LEVEL` (optional, default `INFO`), `BACKUP_DIR` and `BACKUP_REMOTE` (backups, see the runbook). On every `up` the `migrate` service runs `alembic upgrade head` then `oualimp set-app-db-password`, which sets the role's login password from `APP_DB_PASSWORD`, and exits; `api` starts only after it succeeds (`docker compose ... logs migrate` if it does not). Changing the value and running `up` again rotates it. The `api` container never receives `POSTGRES_PASSWORD` (ADR 0003).

The API logs JSON lines to stdout (`docker compose ... logs api`, one `request` line per request with its `request_id`, which the response echoes in `X-Request-ID`; unhandled errors are logged as `unhandled_error` with the traceback). Set `OUALIMP_LOG_LEVEL` (default `INFO`) to change the level.

Operator commands (inside the API container): `docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env exec api oualimp create-admin --username U --full-name N` and `... exec api oualimp audit-verify`. `sh infrastructure/docker/walk-plan2.sh` walks customers, credit limits, deposits and cash closing over HTTP on a fresh stack (see its header).

`sh infrastructure/docker/walk-plan3.sh` walks pricing, order taking, the discount ceiling, credit check, Override and Payment Confirmation (see its header; throwaway stack only).

`sh infrastructure/docker/walk-plan5.sh` walks the customer import (dry run, commit, rerun), paper Delivery Notes, and a backup + restore check.

**Operations** — installing, the go-live checklist (customer import, paper booklets), updates, nightly backups and the monthly restore check, disaster restore and the outage procedure: [docs/ops/runbook.md](docs/ops/runbook.md).

`sh infrastructure/docker/walk-plan4.sh` walks withdrawals, Delivery Notes, barcode gate scan exit, duplicate scan detection, quantity increases, cashier confirmation, early close with account credit, and adjustments.

## Pages by role

Agents, Managers and Cashiers land on a home page listing their pending work, with counts that open the matching list. With many menu sections (Admin, Manager), each section folds; the current page's section opens by itself and the others remember their state per user on that computer.

- **Admin:** Tableau de bord (landing page: the last 7 days by default; period figures per Plant, cash, customer debt, charts by day / Plant / payment method, attention list), Catalogue (products, admixtures), Tarifs (per-Plant Price Lists, immutable and dated), Plafonds (role ceilings), Plants, Users, Journal (audit trail, in French, filterable by user, object type and day).
- **Commercial agent:** home: Orders awaiting Payment Confirmation and Orders being delivered. Clients (statement lines link to their Order), Commandes (list and details; cards on a phone), Nouvelle commande (live quote; cancel an unconfirmed Order), Bons de livraison (creation, print A5 with Code128 barcode, cancellation, paper Delivery Notes entered after an outage), quantity increase request.
- **Manager:** the agent pages (home adds Internal Orders to approve) plus manager actions on an Order: raise the discount, approve an Internal Order, grant an Override, approve internal order increase, reduce quantity, close order early, record adjustment on exited delivery note. Flotte (Véhicules, Chauffeurs, Loueurs: owned or rented trucks and pumps, Out of Service, drivers; Chiffres de la flotte: loads, m³ and estimated km per truck, driver, pump and Lessor over a period). The Admin has the same fleet pages.
- **Cashier:** home: Orders and quantity increases to confirm, and a shortcut to record a Deposit. Caisse, Commandes à confirmer (credit check, Payment Confirmation; also confirms quantity increase payments), Versements du jour, Clôture de caisse, Clôtures (past Cash Closings).
- **Gate guard:** Sortie (scan delivery notes, exit registration, duplicate exit detection with the date of an earlier exit).

With `OUALIMP_DOMAIN=localhost`, Caddy uses its own local certificate authority (browsers will warn unless you trust it); with a real domain pointing at the server, it obtains a Let's Encrypt certificate automatically. Ports 80 and 443 must be open.
