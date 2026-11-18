#!/bin/sh
# End-to-end walk of Plan 2 against a running production-like stack, over HTTP (no browser).
# Usage: COMPOSE="docker compose -p oualimp-p2 -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env" \
#        sh infrastructure/docker/walk-plan2.sh [base_url]
# Needs a fresh database (it creates the admin "walkadmin"). Prints every request and its HTTP status.
set -eu
BASE="${1:-https://localhost}"
: "${COMPOSE:?set COMPOSE to the docker compose command of the stack}"
PW="Walk-$(date +%s)-Pw!"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

$COMPOSE exec -T api oualimp create-admin --username walkadmin --full-name "Walk Admin" --password "$PW"

call() { # call <jar> <METHOD> <path> [json]  -> prints "METHOD path -> status body"
  jar="$1"; m="$2"; p="$3"; d="${4:-}"
  if [ -n "$d" ]; then set -- -H 'Content-Type: application/json' -d "$d"; else set --; fi
  code=$(curl -sk -b "$T/$jar" -c "$T/$jar" -o "$T/out" -w '%{http_code}' -X "$m" "$@" "$BASE$p")
  echo "$m $p -> $code $(head -c 300 "$T/out")"
}
id() { grep -o '"id":"[^"]*"' "$T/out" | head -1 | cut -d'"' -f4; }
login() { call "$1" POST /api/auth/login "{\"username\":\"$2\",\"password\":\"$PW\"}"; }

login admin walkadmin
call admin PUT /api/admin/role-ceilings/commercial_agent '{"credit_limit_max":"100000.00","discount_max_pct":"5.00"}'
call admin POST /api/admin/plants '{"code":"P1","name":"Plant One"}'; PLANT=$(id)
call admin POST /api/admin/users "{\"username\":\"walkagent\",\"full_name\":\"Walk Agent\",\"password\":\"$PW\",\"role\":\"commercial_agent\",\"plant_ids\":[\"$PLANT\"]}"
call admin POST /api/admin/users "{\"username\":\"walkcashier\",\"full_name\":\"Walk Cashier\",\"password\":\"$PW\",\"role\":\"cashier\",\"plant_ids\":[\"$PLANT\"]}"

login agent walkagent
call agent POST /api/customers '{"kind":"business","company_name":"Walk Travaux SARL"}'; CUST=$(id)
call agent PUT "/api/customers/$CUST/credit-limit" '{"credit_limit":"100000.00"}'   # expect 200
call agent PUT "/api/customers/$CUST/credit-limit" '{"credit_limit":"100000.01"}'   # expect 403 credit_limit_above_ceiling

login cashier walkcashier
call cashier POST /api/deposits "{\"customer_id\":\"$CUST\",\"method\":\"cash\",\"amount\":\"15000.00\"}"; DEP=$(id)
call cashier GET "/api/deposits/$DEP/receipt"
call cashier GET /api/cash-closings/preview
call cashier POST /api/cash-closings '{"counted_cash":"15000.00"}'
echo "SPA route: $(curl -sk "$BASE/cash/receipts/$DEP" | grep -c '<div id="root">') match for <div id=\"root\">"

call admin GET '/api/admin/audit?limit=50'
$COMPOSE exec -T api oualimp audit-verify
