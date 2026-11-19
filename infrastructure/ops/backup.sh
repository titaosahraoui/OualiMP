#!/bin/sh
# Nightly database backup: pg_dump (custom format) + the audit head taken at the same time,
# 30 days kept locally and off-site (rclone). Run from the repository root, e.g. from cron:
#   30 1 * * * cd /opt/oualimp && sh infrastructure/ops/backup.sh
# Settings: BACKUP_DIR (default /var/backups/oualimp), BACKUP_REMOTE (an rclone remote:path; empty =
# no off-site copy), COMPOSE_FILE, ENV_FILE; each from the environment or the Compose .env file.
# Exit: 0 ok; 1 the dump failed (no .dump file left behind); 2 dump ok but off-site copy skipped or failed.
set -eu
. "$(dirname "$0")/common.sh"

umask 077
mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%d-%H%M%S)"
dump="$BACKUP_DIR/oualimp-$stamp.dump"
audit="$BACKUP_DIR/oualimp-$stamp.audit"

# The newest audit event (seq hash), kept outside the database: compare it with `oualimp audit-verify`
# to detect removed or rewritten recent events. Taken BEFORE the dump, so the dump always contains it.
if ! psql_db "$DB_NAME" "$HEAD_SQL" > "$audit.partial"; then
  rm -f "$audit.partial"
  echo "error: could not read the audit head: no backup written" >&2
  exit 1
fi

if ! dc exec -T db pg_dump -U oualimp -Fc "$DB_NAME" > "$dump.partial" || [ ! -s "$dump.partial" ]; then
  rm -f "$dump.partial" "$audit.partial"
  echo "error: pg_dump failed: no backup written" >&2
  exit 1
fi
mv "$dump.partial" "$dump"
mv "$audit.partial" "$audit"
echo "backup written: $dump ($(wc -c < "$dump" | tr -d ' ') bytes), audit head: $(cat "$audit")"

find "$BACKUP_DIR" -maxdepth 1 -type f -name 'oualimp-*' -mtime +"$RETENTION_DAYS" -exec rm -f {} +

if [ -z "$BACKUP_REMOTE" ]; then
  echo "warning: BACKUP_REMOTE is not set: off-site copy skipped" >&2
  exit 2
fi
if ! command -v rclone > /dev/null 2>&1; then
  echo "warning: rclone is not installed: off-site copy skipped" >&2
  exit 2
fi
if ! rclone copy "$BACKUP_DIR" "$BACKUP_REMOTE" --include 'oualimp-*.dump' --include 'oualimp-*.audit'; then
  echo "error: off-site copy to $BACKUP_REMOTE failed" >&2
  exit 2
fi
if ! rclone delete "$BACKUP_REMOTE" --min-age "${RETENTION_DAYS}d" --include 'oualimp-*'; then
  echo "error: off-site retention cleanup on $BACKUP_REMOTE failed" >&2
  exit 2
fi
echo "off-site copy ok: $BACKUP_REMOTE"
