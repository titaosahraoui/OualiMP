#!/bin/sh
# End-to-end walk of Plan 4 (withdrawals, gate exit, quantity changes, adjustments) against a running stack over HTTP.
# THROWAWAY STACK ONLY: needs a fresh database (it creates users "walkadmin", "walkagent", "walkcashier", "walkmanager", "walkguard"
# and plant "P1"), e.g. `docker compose -p oualimp-p4 ... up -d --build --wait`, and `down -v` afterwards.
# Usage: COMPOSE="docker compose -p oualimp-p4 -f <repo>/infrastructure/docker/compose.prod.yml --env-file <repo>/infrastructure/docker/.env" \
#        sh infrastructure/docker/walk-plan4.sh [base_url]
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
expect() { grep -qE "$1" "$T/out" || fail "response does not match $1"; }
id() { v=$(grep -o '"id":"[^"]*"' "$T/out" | head -1 | cut -d'"' -f4); [ -n "$v" ] || fail "no id in response"; echo "$v"; }
login() { call "$1" 200 POST /api/auth/login "{\"username\":\"$2\",\"password\":\"$PW\"}"; }

$COMPOSE exec -T api oualimp create-admin --username walkadmin --full-name "Walk Admin" --password "$PW"

login admin walkadmin
call admin 200 PUT /api/admin/role-ceilings/commercial_agent '{"credit_limit_max":"100000.00","discount_max_pct":"5.00"}'
call admin 201 POST /api/admin/plants '{"code":"P1","name":"Plant One"}'; PLANT=$(id)
call admin 201 POST /api/products '{"code":"B25","name":"Beton B25"}'; PROD=$(id)
call admin 201 POST "/api/plants/$PLANT/price-lists" "{\"valid_from\":\"$TODAY\",\"transport_km\":\"50.00\",\"pump_m3\":\"1500.00\",\"pump_km\":\"100.00\",\"products\":[{\"product_id\":\"$PROD\",\"amount\":\"9000.00\"}],\"admixtures\":[]}"
for spec in "walkagent:Walk Agent:commercial_agent" "walkmanager:Walk Manager:manager" "walkcashier:Walk Cashier:cashier" "walkguard:Walk Guard:gate_guard"; do
  u="${spec%%:*}"; rest="${spec#*:}"; n="${rest%%:*}"; r="${rest#*:}"
  call admin 201 POST /api/admin/users "{\"username\":\"$u\",\"full_name\":\"$n\",\"password\":\"$PW\",\"role\":\"$r\",\"plant_ids\":[\"$PLANT\"]}"
done

login agent walkagent
call agent 201 POST /api/customers '{"kind":"business","company_name":"Walk Travaux SARL"}'; CUST=$(id)
ORDER="\"plant_id\":\"$PLANT\",\"kind\":\"sale\",\"customer_id\":\"$CUST\",\"destination\":\"Chantier Walk\",\"km\":0,\"product_id\":\"$PROD\",\"with_pump\":false,\"collected\":true,\"quantity_m3\":\"2.00\",\"discount_pct\":\"0.00\""
call agent 201 POST /api/orders "{$ORDER}"; OID=$(id)
expect "\"number\":\"CMD-P1-$YEAR-000001\""
expect '"total_ttc":"21420.00"'
expect '"status":"awaiting_confirmation"'

login cashier walkcashier
call cashier 201 POST /api/deposits "{\"customer_id\":\"$CUST\",\"plant_id\":\"$PLANT\",\"method\":\"cash\",\"amount\":\"50000.00\"}"
call cashier 200 POST "/api/orders/$OID/confirm-payment"
expect '"status":"open"'
expect '"balance_after":"28580.00"'

login guard walkguard

# Agent creates first withdrawal of 1.50 m3
call agent 201 POST "/api/orders/$OID/withdrawals" '{"quantity_m3":"1.50","truck":"12345-123-16","driver":"Ahmed"}'
expect "\"number\":\"BL-P1-$YEAR-000001\""
expect '"status":"created"'
W1_ID=$(id)

# Trying to withdraw 0.51 m3 when remaining is 0.50 m3 -> 409
call agent 409 POST "/api/orders/$OID/withdrawals" '{"quantity_m3":"0.51","truck":"12345-123-16","driver":"Ahmed"}'
expect 'quantity_exceeds_remaining'

# Gate guard scans exit with lower-case input -> 200
call guard 200 POST /api/gate/exits "{\"bl_number\":\"bl-p1-$YEAR-000001\"}"
expect '"product_code":"B25"'

# Second scan -> 409 already_exited
call guard 409 POST /api/gate/exits "{\"bl_number\":\"BL-P1-$YEAR-000001\"}"
expect 'already_exited'

# Agent requests quantity increase +1.00 m3
call agent 201 POST "/api/orders/$OID/increases" '{"quantity_m3":"1.00"}'
INC_ID=$(id)
expect '"amount_ttc":"10710.00"'
expect '"status":"pending"'

# Cashier confirms increase
call cashier 200 POST "/api/order-increases/$INC_ID/confirm-payment"
expect '"status":"open"'

# Agent creates second withdrawal of 0.50 m3
call agent 201 POST "/api/orders/$OID/withdrawals" '{"quantity_m3":"0.50","truck":"12345-123-16","driver":"Ahmed"}'
expect "\"number\":\"BL-P1-$YEAR-000002\""
W2_ID=$(id)

# Guard scans second exit
call guard 200 POST /api/gate/exits "{\"bl_number\":\"BL-P1-$YEAR-000002\"}"

# Manager closes early (unwithdrawn 1.00 m3 credited back = 10710.00)
login manager walkmanager
call manager 200 POST "/api/orders/$OID/close" '{"reason":"Chantier termine plus tot"}'
expect '"status":"closed_early"'

# Manager records adjustment on BL 1 (returns 0 m3, credit 100.00 DA)
call manager 201 POST "/api/withdrawals/$W1_ID/adjustments" '{"quantity_returned_m3":"0.00","credit_amount":"100.00","reason":"Avoir commercial"}'

# Customer account balance check
call cashier 200 GET "/api/customers/$CUST/account"
expect '"balance":"28680.00"'

# Audit chain verification
$COMPOSE exec -T api oualimp audit-verify | tee "$T/verify"
grep -q 'chain intact' "$T/verify" || fail "audit chain not intact"
echo "WALK OK"
