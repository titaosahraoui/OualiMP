#!/bin/sh
# Smoke test for the production stack, over HTTPS: the API process answers (/api/health/live), the API
# reaches its database (/api/health), the web app is served, and oversize API bodies are refused.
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

check "api live" "/api/health/live" '"status":"ok"'
check "api health (database)" "/api/health" '"status":"ok"'
check "web app served" "/" '<div id="root">'
check "client routes fall back to index.html" "/some/client/route" '<div id="root">'

# Caddy refuses API request bodies over 1 MB (issue #93).
status=$(head -c 2000000 /dev/zero | curl -sk -o /dev/null -w '%{http_code}' -X POST \
  -H 'Content-Type: application/json' --data-binary @- "$BASE/api/auth/login")
if [ "$status" = "413" ]; then
  echo "ok:   oversize api body refused"
else
  echo "FAIL: oversize api body refused (POST $BASE/api/auth/login with 2 MB got $status, expected 413)"
  failed=1
fi

exit $failed
