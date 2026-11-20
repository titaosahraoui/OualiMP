# Build context: repository root.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Dependencies first (cached layer), then the project itself.
COPY apps/api/pyproject.toml apps/api/uv.lock apps/api/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/api/ ./
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH"
COPY infrastructure/docker/api-entrypoint.sh infrastructure/docker/api-migrate.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/api-entrypoint.sh /usr/local/bin/api-migrate.sh

RUN useradd --system --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
ENTRYPOINT ["api-entrypoint.sh"]
