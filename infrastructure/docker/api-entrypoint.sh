#!/bin/sh
# Apply database migrations, give the application role its password, then serve the API.
set -eu
alembic upgrade head
oualimp set-app-db-password
exec uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
