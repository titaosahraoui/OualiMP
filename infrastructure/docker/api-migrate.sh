#!/bin/sh
# One-shot `migrate` service: as the database owner, apply migrations and give the application
# role its login password. Only this container receives the owner password (ADR 0003).
set -eu
alembic upgrade head
oualimp set-app-db-password
