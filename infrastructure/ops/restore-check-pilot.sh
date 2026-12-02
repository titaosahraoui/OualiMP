#!/bin/sh
# Pilot restore check (ADR 0007, runbook §9): decrypts a backup written by backup-pilot.sh, restores it
# into the throw-away database oualimp_restore_check, checks that it holds the audit head recorded with
# the backup, re-verifies the whole audit hash chain (`oualimp audit-verify`), prints row counts, then
# drops it. Run monthly by .github/workflows/restore-check-pilot.yml against a PostgreSQL 16 service
# container; from a PC, against a local PostgreSQL. Never point it at the pilot's Neon database.
# Usage: BACKUP_AGE_KEY_FILE=key.txt sh infrastructure/ops/restore-check-pilot.sh oualimp-<stamp>.dump.age
#   (the matching oualimp-<stamp>.audit.age must sit next to it)
# Connection: the libpq variables PGHOST, PGPORT, PGUSER, PGPASSWORD, of a role that can create databases.
# `oualimp` must be on PATH (apps/api's virtualenv).
# Exit: 0 "restore check ok"; 1 the check failed; 2 usage error.
set -eu

CHECK_DB=oualimp_restore_check
usage() { echo "usage: BACKUP_AGE_KEY_FILE=key.txt sh $0 oualimp-<stamp>.dump.age" >&2; exit 2; }
[ $# -eq 1 ] || usage
dump_age="$1"
[ -f "$dump_age" ] || { echo "error: no backup at $dump_age" >&2; exit 2; }
audit_age="${dump_age%.dump.age}.audit.age"
[ -f "$audit_age" ] || { echo "error: no audit head next to it ($audit_age)" >&2; exit 2; }
[ -n "${BACKUP_AGE_KEY_FILE:-}" ] && [ -f "$BACKUP_AGE_KEY_FILE" ] \
  || { echo "error: BACKUP_AGE_KEY_FILE must name the age private key file" >&2; exit 2; }

fail() { echo "error: $*" >&2; exit 1; }
# psql_check SQL: one value per line; fails (status 1) on any SQL error.
psql_check() {
  _out="$(psql -d "$CHECK_DB" -v ON_ERROR_STOP=1 -At -c "$1")" || return 1
  printf '%s\n' "$_out" | tr -d '\r'
}

umask 077
work="$(mktemp -d)"
cleanup() {
  rm -rf "$work"
  dropdb --if-exists "$CHECK_DB" > /dev/null 2>&1 || true
}
trap cleanup EXIT

# age 1.1 (Ubuntu's, used by the workflow) creates its output only on the first byte written: an empty
# audit head (no audit event yet)
# would leave no file at all, so both exist, empty, beforehand.
: > "$work/dump"
: > "$work/audit"
age -d -i "$BACKUP_AGE_KEY_FILE" -o "$work/dump" "$dump_age" || fail "could not decrypt $dump_age"
age -d -i "$BACKUP_AGE_KEY_FILE" -o "$work/audit" "$audit_age" || fail "could not decrypt $audit_age"

dropdb --if-exists "$CHECK_DB" > /dev/null 2>&1 || true
createdb "$CHECK_DB" || fail "could not create $CHECK_DB"
pg_restore --no-owner --no-privileges --exit-on-error -d "$CHECK_DB" < "$work/dump" \
  || fail "pg_restore of $dump_age failed"

# The head was recorded just before the dump, so the restored database must hold that exact event.
recorded="$(tr -d '\r\n' < "$work/audit")"
if [ -n "$recorded" ]; then
  seq="${recorded%% *}"
  hash="${recorded#* }"
  case "$seq" in '' | *[!0-9]*) fail "unreadable audit head: '$recorded'" ;; esac
  found="$(psql_check "select hash from audit_event where seq = $seq")" || fail "could not read the restored audit trail"
  [ "$found" = "$hash" ] || fail "audit head mismatch: event #$seq is '$found' in the backup, '$hash' recorded"
  echo "audit head #$seq found in the backup"
else
  echo "note: the audit trail was empty when this backup was taken"
fi

# The password reaches psycopg through PGPASSWORD, never on the command line.
oualimp audit-verify --database-url "postgresql+psycopg://${PGUSER}@${PGHOST}:${PGPORT:-5432}/$CHECK_DB" \
  || fail "audit-verify failed on the restored copy: its audit trail is altered or could not be read"

for table in customer account_entry concrete_order withdrawal audit_event; do
  n="$(psql_check "select count(*) from $table")" || fail "table $table is missing from the backup"
  echo "$table: $n rows"
done
echo "restore check ok: $dump_age"
