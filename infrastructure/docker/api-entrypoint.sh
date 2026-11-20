#!/bin/sh
# Apply database migrations, give the application role its password, then serve the API.
set -eu
alembic upgrade head
oualimp set-app-db-password
# The server process must not keep the owner's credentials in its environment.
unset OUALIMP_MIGRATION_DB_PASSWORD OUALIMP_MIGRATION_DB_USER OUALIMP_MIGRATION_DATABASE_URL
exec uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers --forwarded-allow-ips='*'
