#!/bin/sh
# Monthly restore check: restores a backup into the throw-away database oualimp_restore_check, checks
# that its audit head matches the one recorded with the backup, re-verifies the whole audit hash chain
# (`oualimp audit-verify`, run in the API container), prints row counts, then drops it. The API must be
# running. The production database is never touched. Run from the repository root, e.g. from cron:
#   0 4 1 * * cd /opt/oualimp && sh infrastructure/ops/restore-check.sh
# Usage: sh infrastructure/ops/restore-check.sh [path/to/oualimp-YYYYmmdd-HHMMSS.dump]   (default: newest)
# Exit: 0 "restore check ok"; 1 anything else.
set -eu
. "$(dirname "$0")/common.sh"

CHECK_DB=oualimp_restore_check
fail() { echo "error: $*" >&2; exit 1; }

dump="${1:-$(ls -t "$BACKUP_DIR"/oualimp-*.dump 2>/dev/null | head -1)}"
[ -n "$dump" ] && [ -f "$dump" ] || fail "no backup found (looked in $BACKUP_DIR)"
audit="${dump%.dump}.audit"
[ -f "$audit" ] || fail "no audit head recorded next to $dump"

drop_check_db() { dc exec -T db dropdb -U oualimp --if-exists "$CHECK_DB" > /dev/null 2>&1 || true; }
trap drop_check_db EXIT
drop_check_db
dc exec -T db createdb -U oualimp "$CHECK_DB" || fail "could not create $CHECK_DB"
dc exec -T db pg_restore -U oualimp --no-owner --no-privileges --exit-on-error -d "$CHECK_DB" < "$dump" \
  || fail "pg_restore of $dump failed"

# The head was recorded just before the dump, so the restored database must hold that exact event
# (events written during the dump may follow it).
recorded="$(tr -d '\r\n' < "$audit")"
if [ -n "$recorded" ]; then
  seq="${recorded%% *}"
  hash="${recorded#* }"
  case "$seq" in '' | *[!0-9]*) fail "unreadable audit head in $audit: '$recorded'" ;; esac
  found="$(psql_db "$CHECK_DB" "select hash from audit_event where seq = $seq")" || fail "could not read the restored audit trail"
  [ "$found" = "$hash" ] || fail "audit head mismatch: event #$seq is '$found' in the backup, '$hash' recorded"
  echo "audit head #$seq found in the backup"
else
  echo "note: the audit trail was empty when this backup was taken"
fi

# Re-verify the whole hash chain of the restored copy with `oualimp audit-verify`. It runs in the API
# container, which holds only the application role's password, so that role is given read access to
# the restored audit trail (and nothing else; the copy is dropped at exit).
psql_db "$CHECK_DB" "grant select on audit_event to oualimp_app" > /dev/null \
  || fail "could not grant read access to the restored audit trail"
# shellcheck disable=SC2016  # expanded inside the container, from its environment
dc exec -T api sh -c 'PGPASSWORD="$OUALIMP_DB_PASSWORD" exec oualimp audit-verify --database-url \
  "postgresql+psycopg://$OUALIMP_DB_USER@$OUALIMP_DB_HOST:${OUALIMP_DB_PORT:-5432}/'"$CHECK_DB"'"' \
  || fail "audit-verify failed on the restored copy: its audit trail is altered or could not be read"

for table in customer account_entry concrete_order withdrawal audit_event; do
  n="$(psql_db "$CHECK_DB" "select count(*) from $table")" || fail "table $table is missing from the backup"
  echo "$table: $n rows"
done
echo "restore check ok: $dump"
