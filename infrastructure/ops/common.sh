# Shared settings for the ops scripts (sourced, not run). Run the scripts from the repository root.
# Each setting comes from the environment, else from the Compose .env file, else the default.

COMPOSE_FILE="${COMPOSE_FILE:-infrastructure/docker/compose.prod.yml}"
ENV_FILE="${ENV_FILE:-infrastructure/docker/.env}"

# env_value KEY: KEY's value in $ENV_FILE (last assignment wins), empty if absent. One pair of
# surrounding quotes is removed, as Compose does: KEY="a b" and KEY='a b' both give a b.
env_value() {
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^$1=//p" "$ENV_FILE" | tail -1 | tr -d '\r' | sed -e 's/^"\(.*\)"$/\1/' -e t -e "s/^'\(.*\)'$/\1/"
}

BACKUP_DIR="${BACKUP_DIR-$(env_value BACKUP_DIR)}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/oualimp}"
BACKUP_REMOTE="${BACKUP_REMOTE-$(env_value BACKUP_REMOTE)}"
RETENTION_DAYS=30
DB_NAME="${DB_NAME:-oualimp}"  # the database backed up (the Compose stack's; override only for testing)

# Compose reads the whole file on every command, and compose.prod.yml requires GIT_SHA (the web build id).
# Only a build uses its value; for backups and checks any non-empty value will do.
export GIT_SHA="${GIT_SHA:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"

dc() {
  if [ -f "$ENV_FILE" ]; then
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"
  else
    docker compose -f "$COMPOSE_FILE" "$@"
  fi
}

# psql_db DB SQL: one value per line, no headers; fails (status 1) on any SQL error.
psql_db() {
  _out="$(dc exec -T db psql -U oualimp -d "$1" -v ON_ERROR_STOP=1 -At -c "$2")" || return 1
  printf '%s\n' "$_out" | tr -d '\r'
}

HEAD_SQL="select seq || ' ' || hash from audit_event order by seq desc limit 1"
