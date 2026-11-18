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
```

The dev database listens on **55432** so it does not clash with locally installed PostgreSQL servers (5432–5434).

## Production (single VPS)

The stack is PostgreSQL + API + Caddy (TLS, serves the web build, proxies `/api`). Migrations run automatically when the API starts, as the database owner; the API itself connects as the non-owner role `oualimp_app` (password `APP_DB_PASSWORD`), which cannot alter tables, disable triggers or truncate (ADR 0003).

```bash
cp infrastructure/docker/.env.example infrastructure/docker/.env   # set OUALIMP_DOMAIN, POSTGRES_PASSWORD and APP_DB_PASSWORD
docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build --wait
sh infrastructure/docker/smoke.sh https://<your-domain>   # checks API health and the web app over HTTPS
```

With `OUALIMP_DOMAIN=localhost`, Caddy uses its own local certificate authority (browsers will warn unless you trust it); with a real domain pointing at the server, it obtains a Let's Encrypt certificate automatically. Ports 80 and 443 must be open.
