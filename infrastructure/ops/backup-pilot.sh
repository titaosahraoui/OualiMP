#!/bin/sh
# Pilot backup (ADR 0007, runbook §9): the audit head, then pg_dump (custom format), both encrypted
# with age to BACKUP_AGE_RECIPIENT (a public key), written to OUT_DIR as
#   oualimp-<UTC stamp>.dump.age and oualimp-<UTC stamp>.audit.age
# No plain copy is left behind. Run nightly by .github/workflows/backup-pilot.yml; works from a PC too.
# Usage: sh infrastructure/ops/backup-pilot.sh OUT_DIR
# Connection: the libpq variables PGHOST, PGPORT, PGUSER (the owner), PGPASSWORD, PGDATABASE, PGSSLMODE.
# Exit: 0 ok; 1 the backup failed (nothing written to OUT_DIR); 2 usage error.
set -eu
. "$(dirname "$0")/common.sh"

usage() { echo "usage: BACKUP_AGE_RECIPIENT=age1... sh $0 OUT_DIR" >&2; exit 2; }
[ $# -eq 1 ] || usage
[ -n "${BACKUP_AGE_RECIPIENT:-}" ] || { echo "error: BACKUP_AGE_RECIPIENT is not set" >&2; usage; }
out_dir="$1"

umask 077
mkdir -p "$out_dir"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "error: $*: no backup written" >&2; exit 1; }

stamp="$(date -u +%Y%m%d-%H%M%S)"
name="oualimp-$stamp"

# Taken BEFORE the dump, so the dump always contains it (see backup.sh).
psql -v ON_ERROR_STOP=1 -At -c "$HEAD_SQL" > "$work/audit" || fail "could not read the audit head"
pg_dump -Fc > "$work/dump" || fail "pg_dump failed"
[ -s "$work/dump" ] || fail "pg_dump wrote an empty dump"

age -r "$BACKUP_AGE_RECIPIENT" -o "$work/dump.age" "$work/dump" || fail "age could not encrypt the dump"
age -r "$BACKUP_AGE_RECIPIENT" -o "$work/audit.age" "$work/audit" || fail "age could not encrypt the audit head"
mv "$work/dump.age" "$out_dir/$name.dump.age"
mv "$work/audit.age" "$out_dir/$name.audit.age"
echo "backup written: $out_dir/$name.dump.age ($(wc -c < "$out_dir/$name.dump.age" | tr -d ' ') bytes), audit head: $(tr -d '\r\n' < "$work/audit")"
