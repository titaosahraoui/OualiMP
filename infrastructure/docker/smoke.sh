#!/bin/sh
# Smoke test for the production stack: HTTPS health of the API and the web app being served.
# Usage: sh infrastructure/docker/smoke.sh [base_url]   (default https://localhost)
set -u
BASE="${1:-https://localhost}"
failed=0

check() { # check <label> <path> <expected substring>
  if curl -fsSk "$BASE$2" | grep -qF "$3"; then
    echo "ok:   $1"
  else
    echo "FAIL: $1 ($BASE$2 does not contain $3)"
    failed=1
  fi
}

check "api health" "/api/health" '"status":"ok"'
check "web app served" "/" '<div id="root">'
check "client routes fall back to index.html" "/some/client/route" '<div id="root">'

exit $failed
