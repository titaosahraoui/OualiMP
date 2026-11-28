#!/bin/sh
# Throwaway production stack for the end-to-end suite. Run from the repository root:
#   sh e2e/stack.sh up|seed|audit-verify|rebuild-web|down|logs
# `up` builds compose.prod.yml from the working tree, waits for health, runs the smoke test, then seeds.
set -eu
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-oualimp-e2e}"
export COMPOSE_PROJECT_NAME
case "$COMPOSE_PROJECT_NAME" in
  *-e2e) ;;
  *) echo "refusing: COMPOSE_PROJECT_NAME must end in -e2e (this script destroys the stack's volumes)" >&2; exit 1 ;;
esac
GIT_SHA="${GIT_SHA:-$(git rev-parse --short HEAD)}"
export GIT_SHA
DC="docker compose -f infrastructure/docker/compose.prod.yml --env-file e2e/.env.e2e"

case "${1:-}" in
  up)
    $DC up -d --build --wait
    sh infrastructure/docker/smoke.sh "${BASE_URL:-https://localhost}"
    $DC exec -T api oualimp seed
    ;;
  seed) $DC exec -T api oualimp seed ;;
  audit-verify) $DC exec -T api oualimp audit-verify ;;
  rebuild-web) $DC up -d --build --no-deps --wait caddy ;;
  down) $DC down -v ;;
  logs) $DC logs --no-color ;;
  *) echo "usage: $0 up|seed|audit-verify|rebuild-web|down|logs" >&2; exit 2 ;;
esac
