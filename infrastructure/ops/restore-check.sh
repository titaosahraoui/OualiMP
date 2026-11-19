#!/bin/sh
# Monthly restore check: restores a backup into the throw-away database oualimp_restore_check, checks
# that its audit head matches the one recorded with the backup, prints row counts, then drops it.
# The production database is never touched. Run from the repository root, e.g. from cron:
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

for table in customer account_entry concrete_order withdrawal audit_event; do
  n="$(psql_db "$CHECK_DB" "select count(*) from $table")" || fail "table $table is missing from the backup"
  echo "$table: $n rows"
done
echo "restore check ok: $dump"
