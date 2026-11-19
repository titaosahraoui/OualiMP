#!/bin/sh
# End-to-end walk of Plan 3 (pricing and orders) against a running production-like stack, over HTTP (no browser).
# THROWAWAY STACK ONLY: needs a fresh database (it creates the admin "walkadmin", users
# "walkagent"/"walkmanager"/"walkcashier" and plant "P1"), e.g. `docker compose -p oualimp-p3 ... up -d --build --wait`,
# and `down -v` afterwards.
# Usage: COMPOSE="docker compose -p oualimp-p3 -f <repo>/infrastructure/docker/compose.prod.yml --env-file <repo>/infrastructure/docker/.env" \
#        sh infrastructure/docker/walk-plan3.sh [base_url]
# Every step states the HTTP status it expects; the script stops with a non-zero exit at the first mismatch.
set -eu
BASE="${1:-https://localhost}"
: "${COMPOSE:?set COMPOSE to the docker compose command of the stack}"
PW="Walk-$(date +%s)-Pw!"
TODAY="$(TZ=Africa/Algiers date +%F)"
YEAR="${TODAY%%-*}"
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
call admin 201 POST /api/products '{"code":"B25","name":"Beton B25"}'; PROD=$(id)
call admin 201 POST "/api/plants/$PLANT/price-lists" "{\"valid_from\":\"$TODAY\",\"transport_km\":\"50.00\",\"pump_m3\":\"1500.00\",\"pump_km\":\"100.00\",\"products\":[{\"product_id\":\"$PROD\",\"amount\":\"9000.00\"}],\"admixtures\":[]}"
for spec in "walkagent:Walk Agent:commercial_agent" "walkmanager:Walk Manager:manager" "walkcashier:Walk Cashier:cashier"; do
  u="${spec%%:*}"; rest="${spec#*:}"; n="${rest%%:*}"; r="${rest#*:}"
  call admin 201 POST /api/admin/users "{\"username\":\"$u\",\"full_name\":\"$n\",\"password\":\"$PW\",\"role\":\"$r\",\"plant_ids\":[\"$PLANT\"]}"
done

login agent walkagent
call agent 201 POST /api/customers '{"kind":"business","company_name":"Walk Travaux SARL"}'; CUST=$(id)
ORDER="\"plant_id\":\"$PLANT\",\"kind\":\"sale\",\"customer_id\":\"$CUST\",\"destination\":\"Chantier Walk\",\"km\":0,\"product_id\":\"$PROD\",\"with_pump\":false,\"collected\":true,\"quantity_m3\":\"2.00\""
call agent 403 POST /api/orders "{$ORDER,\"discount_pct\":\"5.01\"}"
expect 'discount_above_ceiling'
call agent 201 POST /api/orders "{$ORDER,\"discount_pct\":\"0.00\"}"; OID=$(id)
expect "\"number\":\"CMD-P1-$YEAR-000001\""
expect '"total_ttc":"21420.00"'
expect '"status":"awaiting_confirmation"'

login cashier walkcashier
call cashier 409 POST "/api/orders/$OID/confirm-payment"
expect 'credit_limit_exceeded'

login manager walkmanager
call manager 201 POST "/api/orders/$OID/override" '{"reason":"Client de confiance, accord du directeur"}'

call cashier 200 POST "/api/orders/$OID/confirm-payment"
expect '"balance_after":"-21420.00"'
expect '"override_used":true'
call cashier 409 POST "/api/orders/$OID/confirm-payment"
expect 'order_not_awaiting_confirmation'

call admin 200 GET '/api/admin/audit?limit=50'
expect 'override\.granted'
expect 'override\.used'
$COMPOSE exec -T api oualimp audit-verify | tee "$T/verify"
grep -q 'chain intact' "$T/verify" || fail "audit chain not intact"
echo "WALK OK"
