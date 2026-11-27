# Build context: repository root. Builds the SPA, then serves it with Caddy (which also proxies /api).
FROM node:22-bookworm-slim AS build
RUN corepack enable
WORKDIR /repo

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
COPY packages/contracts/package.json packages/contracts/
RUN pnpm install --frozen-lockfile

COPY apps/web/ apps/web/
COPY packages/contracts/ packages/contracts/
# Git SHA of the build (compose passes it); a new build discards the dashboard a device saved from an older one.
ARG VITE_BUILD_ID=dev
ENV VITE_BUILD_ID=$VITE_BUILD_ID
RUN pnpm --filter web build

FROM caddy:2
COPY infrastructure/docker/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /repo/apps/web/dist /srv
