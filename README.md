# OualiMP

ERP for a public-works materials company — concrete sales and the company cash desk first.
Architecture: [docs/architecture/overview.md](docs/architecture/overview.md) · Vocabulary: [GLOSSARY.md](GLOSSARY.md)

## Prerequisites

- Docker Desktop (with Compose)
- Python 3.13 + [uv](https://docs.astral.sh/uv/)
- Node 22 + pnpm 11

## Development

```bash
pnpm dev:db          # PostgreSQL 16 on localhost:5433 (databases: oualimp, oualimp_test)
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

The dev database listens on **5433** so it does not clash with a locally installed PostgreSQL on 5432.
