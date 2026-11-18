#!/bin/sh
# End-to-end walk of Plan 2 against a running production-like stack, over HTTP (no browser).
# THROWAWAY STACK ONLY: needs a fresh database (it creates the admin "walkadmin", users
# "walkagent"/"walkcashier" and plant "P1"), e.g. `docker compose -p oualimp-p2 ... up -d --build --wait`,
# and `down -v` afterwards.
# Usage: COMPOSE="docker compose -p oualimp-p2 -f <repo>/infrastructure/docker/compose.prod.yml --env-file <repo>/infrastructure/docker/.env" \
#        sh infrastructure/docker/walk-plan2.sh [base_url]
# Every step states the HTTP status it expects; the script stops with a non-zero exit at the first mismatch.
set -eu
BASE="${1:-https://localhost}"
: "${COMPOSE:?set COMPOSE to the docker compose command of the stack}"
PW="Walk-$(date +%s)-Pw!"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

# call <jar> <expected status> <METHOD> <path> [json]; the response body is left in $T/out
call() {
  jar="$1"; want="$2"; m="$3"; p="$4"; d="${5:-}"
  if [ -n "$d" ]; then set -- -H 'Content-Type: application/json' -d "$d"; else set --; fi
  code=$(curl -sk -b "$T/$jar" -c "$T/$jar" -o "$T/out" -w '%{http_code}' -X "$m" "$@" "$BASE$p")
  echo "$m $p -> $code $(head -c 300 "$T/out")"
  [ "$code" = "$want" ] || fail "$m $p returned $code, expected $want"
}
expect() { grep -qE "$1" "$T/out" || fail "response does not match $1"; } # expect <regex> on the last body
id() { v=$(grep -o '"id":"[^"]*"' "$T/out" | head -1 | cut -d'"' -f4); [ -n "$v" ] || fail "no id in response"; echo "$v"; }
login() { call "$1" 200 POST /api/auth/login "{\"username\":\"$2\",\"password\":\"$PW\"}"; }

$COMPOSE exec -T api oualimp create-admin --username walkadmin --full-name "Walk Admin" --password "$PW"

login admin walkadmin
call admin 200 PUT /api/admin/role-ceilings/commercial_agent '{"credit_limit_max":"100000.00","discount_max_pct":"5.00"}'
call admin 201 POST /api/admin/plants '{"code":"P1","name":"Plant One"}'; PLANT=$(id)
call admin 201 POST /api/admin/users "{\"username\":\"walkagent\",\"full_name\":\"Walk Agent\",\"password\":\"$PW\",\"role\":\"commercial_agent\",\"plant_ids\":[\"$PLANT\"]}"
call admin 201 POST /api/admin/users "{\"username\":\"walkcashier\",\"full_name\":\"Walk Cashier\",\"password\":\"$PW\",\"role\":\"cashier\",\"plant_ids\":[\"$PLANT\"]}"

login agent walkagent
call agent 201 POST /api/customers '{"kind":"business","company_name":"Walk Travaux SARL"}'; CUST=$(id)
call agent 200 PUT "/api/customers/$CUST/credit-limit" '{"credit_limit":"100000.00"}'
expect '"credit_limit":"100000.00"'
call agent 403 PUT "/api/customers/$CUST/credit-limit" '{"credit_limit":"100000.01"}'
expect 'credit_limit_above_ceiling'

login cashier walkcashier
call cashier 201 POST /api/deposits "{\"customer_id\":\"$CUST\",\"method\":\"cash\",\"amount\":\"15000.00\"}"; DEP=$(id)
expect '"number":"RC-[0-9]{4}-000001"'
call cashier 200 GET "/api/deposits/$DEP/receipt"
expect '"number":"RC-[0-9]{4}-000001"'
call cashier 200 GET /api/cash-closings/preview
expect '"expected_cash":"15000.00","cash_deposit_count":1'
call cashier 201 POST /api/cash-closings '{"counted_cash":"15000.00"}'
expect '"difference":"0.00"'

code=$(curl -sk -o "$T/out" -w '%{http_code}' "$BASE/cash/receipts/$DEP")
[ "$code" = 200 ] && grep -qF '<div id="root">' "$T/out" || fail "SPA route /cash/receipts/<id> not served as index.html ($code)"
echo "GET /cash/receipts/$DEP -> 200 SPA index.html"

call admin 200 GET '/api/admin/audit?limit=50'
expect 'customer\.credit_limit_changed'
expect 'cash_closing\.created'
$COMPOSE exec -T api oualimp audit-verify | tee "$T/verify"
grep -q 'chain intact' "$T/verify" || fail "audit chain not intact"
echo "WALK OK"
