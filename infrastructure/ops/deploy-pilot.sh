#!/bin/sh
# Pilot deploy (ADR 0007, runbook §9), in this order, stopping at the first failure:
#   1. migrate Neon as the owner (infrastructure/docker/api-migrate.sh: alembic upgrade head, then
#      oualimp set-app-db-password), so a failed migration deploys nothing;
#   2. call the API's Render deploy hook and wait until that deploy is live (at most POLL_TIMEOUT s);
#   3. check SITE_URL/api/health through the web app's rewrite;
#   4. call the web app's deploy hook.
# Run by .github/workflows/deploy-pilot.yml; works from a PC too, with apps/api's virtualenv on PATH.
# Both services deploy DEPLOY_SHA (the commit checked out and migrated), not the branch's latest commit:
# with two merges in a row, the deploy of the first must not ship the second before its migration.
# Settings (environment): OUALIMP_DB_HOST, OUALIMP_DB_NAME, OUALIMP_DB_SSLMODE, OUALIMP_DB_USER,
#   OUALIMP_DB_PASSWORD (app role), OUALIMP_MIGRATION_DB_PASSWORD (owner) for step 1;
#   RENDER_API_DEPLOY_HOOK, RENDER_WEB_DEPLOY_HOOK, RENDER_API_KEY, RENDER_API_SERVICE_ID, SITE_URL,
#   DEPLOY_SHA (full commit SHA);
#   optional POLL_INTERVAL (10 s), POLL_TIMEOUT (900 s).
# Never run with `sh -x`: the hooks and the API key would be printed.
# Exit: 0 deployed; 1 a step failed; 2 a setting is missing.
set -eu

for key in RENDER_API_DEPLOY_HOOK RENDER_WEB_DEPLOY_HOOK RENDER_API_KEY RENDER_API_SERVICE_ID SITE_URL DEPLOY_SHA; do
  eval "value=\${$key:-}"
  [ -n "$value" ] || { echo "error: $key is not set" >&2; exit 2; }
done
POLL_INTERVAL="${POLL_INTERVAL:-10}"
POLL_TIMEOUT="${POLL_TIMEOUT:-900}"
repo="$(cd "$(dirname "$0")/../.." && pwd)"
fail() { echo "error: $*" >&2; exit 1; }

echo "== migrating the database"
(cd "$repo/apps/api" && sh "$repo/infrastructure/docker/api-migrate.sh") || fail "migration failed: nothing deployed"
migration_head="$(cd "$repo/apps/api" && alembic current 2> /dev/null | tail -1)"
echo "migration head: ${migration_head:-unknown}"

echo "== deploying the API"
hook_reply="$(curl -fsS -X POST "$RENDER_API_DEPLOY_HOOK&ref=$DEPLOY_SHA")" || fail "the API deploy hook failed"
deploy_id="$(printf '%s' "$hook_reply" | sed -n 's/.*"id" *: *"\(dep-[^"]*\)".*/\1/p')"
[ -n "$deploy_id" ] || fail "the API deploy hook did not answer with a deploy id"
echo "API deploy $deploy_id started"

waited=0
while :; do
  deploy_json="$(curl -fsS -H "Authorization: Bearer $RENDER_API_KEY" -H "Accept: application/json" \
    "https://api.render.com/v1/services/$RENDER_API_SERVICE_ID/deploys/$deploy_id")" || deploy_json=""
  status="$(printf '%s' "$deploy_json" | sed -n 's/.*"status" *: *"\([a-z_]*\)".*/\1/p')"
  case "$status" in
    live) break ;;
    *failed | canceled | deactivated) fail "API deploy $deploy_id ended $status: the web app was not deployed" ;;
  esac
  [ "$waited" -lt "$POLL_TIMEOUT" ] || fail "API deploy $deploy_id not live after ${POLL_TIMEOUT}s (last status: ${status:-unknown})"
  sleep "$POLL_INTERVAL"
  waited=$((waited + POLL_INTERVAL))
done
echo "API deploy $deploy_id is live"

curl -fsS --retry 5 --retry-delay 10 --retry-all-errors "$SITE_URL/api/health" > /dev/null \
  || fail "$SITE_URL/api/health does not answer: the web app was not deployed"
echo "$SITE_URL/api/health ok"

echo "== deploying the web app"
curl -fsS -X POST "$RENDER_WEB_DEPLOY_HOOK&ref=$DEPLOY_SHA" > /dev/null || fail "the web app deploy hook failed"
echo "deployed $DEPLOY_SHA: migration head ${migration_head:-unknown}; web app deploy started"
