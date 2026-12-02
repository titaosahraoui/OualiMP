#!/bin/sh
# Serve the API as the application role. Migrations ran before, in the one-shot `migrate`
# service; this container never receives the database owner's password (ADR 0003).
# Render sets PORT (the pilot, ADR 0007); everywhere else the API listens on 8000.
# FORWARDED_ALLOW_IPS: the proxies trusted in X-Forwarded-For. Unset (the VPS): `*`, safe because only Caddy
# reaches the API and Caddy replaces the header. Set on Render, where clients reach the API (render.yaml).
set -eu
exec uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
