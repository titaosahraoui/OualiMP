#!/bin/sh
# Serve the API as the application role. Migrations ran before, in the one-shot `migrate`
# service; this container never receives the database owner's password (ADR 0003).
set -eu
exec uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers --forwarded-allow-ips='*'
