#!/bin/sh
# Apply database migrations, then serve the API.
set -eu
alembic upgrade head
exec uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
