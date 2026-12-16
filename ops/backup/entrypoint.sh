#!/usr/bin/env bash
# Export the container env for cron jobs, configure mc aliases, then run cron in the foreground.
set -euo pipefail
export TZ=Africa/Addis_Ababa
{
  printenv | grep -E '^(PG|BACKUP_|OFFSITE_REMOTE|MC_|RESTORE_PGUSER|ALERT_|TZ)' | sed 's/^/export /'
  [ -n "${PGPASSWORD_FILE:-}" ] && echo "export PGPASSWORD=$(cat "$PGPASSWORD_FILE")"
  [ -n "${RESTORE_PGPASSWORD_FILE:-}" ] && echo "export RESTORE_PGPASSWORD=$(cat "$RESTORE_PGPASSWORD_FILE")"
} > /etc/jca-backup.env
chmod 600 /etc/jca-backup.env
mc alias set jca http://minio:9000 "$S3_ACCESS_KEY" "$S3_SECRET_KEY" >/dev/null
if [ -n "${OFFSITE_S3_URL:-}" ]; then
  mc alias set offsite "$OFFSITE_S3_URL" "$OFFSITE_S3_ACCESS_KEY" "$OFFSITE_S3_SECRET_KEY" >/dev/null
fi
exec cron -f
