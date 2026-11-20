#!/bin/sh
# End-to-end walk of Plan 5 (go-live): customer import, paper Delivery Notes, backup + restore check.
# THROWAWAY STACK ONLY: needs a fresh database (it creates users "walkadmin", "walkagent", "walkcashier",
# plant "P1" and customers W001-W003). Run from the repository root, with the stack's project name exported
# so the backup scripts reach the same stack, e.g.:
#   export COMPOSE_PROJECT_NAME=oualimp-p5
#   docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build --wait
#   COMPOSE="docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env" \
#     sh infrastructure/docker/walk-plan5.sh [base_url]
#   docker compose ... down -v
set -eu
BASE="${1:-https://localhost}"
: "${COMPOSE:?set COMPOSE to the docker compose command of the stack}"
PW="Walk-$(date +%s)-Pw!"
TODAY="$(TZ=Africa/Algiers date +%F)"
YEAR="${TODAY%%-*}"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok:   $*"; }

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

# --- setup -----------------------------------------------------------------------------------
$COMPOSE exec -T api oualimp create-admin --username walkadmin --full-name "Walk Admin" --password "$PW"
login admin walkadmin
call admin 201 POST /api/admin/plants '{"code":"P1","name":"Plant One"}'; PLANT=$(id)
call admin 201 POST /api/products '{"code":"B25","name":"Beton B25"}'; PROD=$(id)
call admin 201 POST "/api/plants/$PLANT/price-lists" "{\"valid_from\":\"$TODAY\",\"transport_km\":\"50.00\",\"pump_m3\":\"1500.00\",\"pump_km\":\"100.00\",\"products\":[{\"product_id\":\"$PROD\",\"amount\":\"9000.00\"}],\"admixtures\":[]}"
for spec in "walkagent:Walk Agent:commercial_agent" "walkcashier:Walk Cashier:cashier"; do
  u="${spec%%:*}"; rest="${spec#*:}"; n="${rest%%:*}"; r="${rest#*:}"
  call admin 201 POST /api/admin/users "{\"username\":\"$u\",\"full_name\":\"$n\",\"password\":\"$PW\",\"role\":\"$r\",\"plant_ids\":[\"$PLANT\"]}"
done

# --- customer import ---------------------------------------------------------------------------
printf 'N°Client;Nom/Prénom;Entreprise;Téléphone;Solde;Dette;Dette max\r\nW001;;Walk Travaux SARL;0550 12 34 56;50 000,00;0;100 000\r\nW002;Amine Walk;;;0;2500;0\r\nW003;Nadia Walk;;;300;300;\r\n' \
  | iconv -f UTF-8 -t CP1252 > "$T/clients.csv"
$COMPOSE cp "$T/clients.csv" api:/tmp/clients.csv
# MSYS_NO_PATHCONV: stops a Windows shell (MSYS) rewriting the container path /tmp/clients.csv; no effect on Linux.

MSYS_NO_PATHCONV=1 $COMPOSE exec -T api oualimp import-customers /tmp/clients.csv --by walkadmin > "$T/imp" 2>&1 || fail "dry run failed: $(cat "$T/imp")"
grep -q "3 to create, opening total 47500.00" "$T/imp" && grep -q "dry run: nothing written" "$T/imp" || fail "dry run output: $(cat "$T/imp")"
ok "import dry run"
login agent walkagent
call agent 200 GET "/api/customers?q=W00"; [ "$(cat "$T/out")" = "[]" ] || fail "dry run wrote customers"

MSYS_NO_PATHCONV=1 $COMPOSE exec -T api oualimp import-customers /tmp/clients.csv --by walkadmin --commit > "$T/imp" 2>&1 || fail "import failed: $(cat "$T/imp")"
grep -q "3 created, opening total 47500.00" "$T/imp" || fail "import output: $(cat "$T/imp")"
ok "import commit"
MSYS_NO_PATHCONV=1 $COMPOSE exec -T api oualimp import-customers /tmp/clients.csv --by walkadmin --commit > "$T/imp" 2>&1 || fail "rerun failed: $(cat "$T/imp")"
grep -q "skipped (already imported): W001, W002, W003" "$T/imp" && grep -q "0 created" "$T/imp" || fail "rerun output: $(cat "$T/imp")"
ok "import rerun skips everything"

login cashier walkcashier
call cashier 200 GET "/api/customers?q=W001"; expect '"legacy_number":"W001"'; expect '"credit_limit":"100000.00"'; CUST=$(id)
call cashier 200 GET "/api/customers/$CUST/account"; expect '"balance":"50000.00"'
call cashier 200 GET "/api/customers?q=W002"; W2=$(id)
call cashier 200 GET "/api/customers/$W2/account"; expect '"balance":"-2500.00"'; expect '"debt":"2500.00"'
ok "opening balances"

# --- paper Delivery Note -------------------------------------------------------------------------
ORDER="\"plant_id\":\"$PLANT\",\"kind\":\"sale\",\"customer_id\":\"$CUST\",\"destination\":\"Chantier Walk\",\"km\":0,\"product_id\":\"$PROD\",\"with_pump\":false,\"collected\":true,\"quantity_m3\":\"2.00\",\"discount_pct\":\"0.00\""
call agent 201 POST /api/orders "{$ORDER}"; OID=$(id)
expect '"total_ttc":"21420.00"'
call cashier 200 POST "/api/orders/$OID/confirm-payment"
expect '"balance_after":"28580.00"'

EXITED="$(TZ=Africa/Algiers date -d '10 minutes ago' +%FT%H:%M:00)+01:00"
PAPER="{\"paper_number\":\"blp-p1-000001\",\"quantity_m3\":\"1.50\",\"truck\":\"12345-123-16\",\"driver\":\"Ahmed\",\"exited_at\":\"$EXITED\"}"
call agent 201 POST "/api/orders/$OID/paper-withdrawals" "$PAPER"
expect '"number":"BLP-P1-000001"'; expect '"status":"exited"'; expect '"paper":true'
call agent 409 POST "/api/orders/$OID/paper-withdrawals" "$PAPER"; expect 'paper_number_taken'
call agent 409 POST "/api/orders/$OID/paper-withdrawals" "{\"paper_number\":\"BLP-P1-000002\",\"quantity_m3\":\"0.51\",\"truck\":\"T1\",\"driver\":\"Ahmed\",\"exited_at\":\"$EXITED\"}"
expect 'quantity_exceeds_remaining'
call agent 200 GET "/api/orders/$OID"; expect '"withdrawn_m3":"1.50"'; expect '"status":"in_progress"'
ok "paper delivery notes"

# --- backup + restore check ------------------------------------------------------------------------
export BACKUP_DIR="$T/backups" BACKUP_REMOTE=
status=0; sh infrastructure/ops/backup.sh || status=$?
[ "$status" = 2 ] || fail "backup.sh exited $status, expected 2 (no off-site remote)"
ls "$BACKUP_DIR"/oualimp-*.dump > /dev/null || fail "no dump written"
ok "backup (local only, exit 2 as expected)"
sh infrastructure/ops/restore-check.sh | tee "$T/restore"
grep -q "restore check ok" "$T/restore" && grep -q "chain intact" "$T/restore" && grep -q "customer: 3 rows" "$T/restore" || fail "restore check"
ok "restore check"

$COMPOSE exec -T api oualimp audit-verify | tee "$T/verify"
grep -q 'chain intact' "$T/verify" || fail "audit chain not intact"
echo "WALK OK"
