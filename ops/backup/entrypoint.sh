#!/usr/bin/env bash
# Export the container env (and the rclone off-site target) for cron jobs, then run cron in the foreground.
set -euo pipefail
export TZ=Africa/Addis_Ababa
{
  printenv | grep -E '^(PG|BACKUP_|OFFSITE_REMOTE|OBJECTS_DIR|RESTORE_PGUSER|ALERT_|TZ)' | sed "s/'/'\\\\''/g; s/=/='/; s/\$/'/; s/^/export /"
  [ -n "${PGPASSWORD_FILE:-}" ] && echo "export PGPASSWORD='$(cat "$PGPASSWORD_FILE")'"
  [ -n "${RESTORE_PGPASSWORD_FILE:-}" ] && echo "export RESTORE_PGPASSWORD='$(cat "$RESTORE_PGPASSWORD_FILE")'"
  # Off-site S3 target for rclone (remote name "offsite"), configured from .env.
  if [ -n "${OFFSITE_S3_URL:-}" ]; then
    echo "export RCLONE_CONFIG_OFFSITE_TYPE=s3 RCLONE_CONFIG_OFFSITE_PROVIDER=Other"
    echo "export RCLONE_CONFIG_OFFSITE_ENDPOINT='${OFFSITE_S3_URL}'"
    echo "export RCLONE_CONFIG_OFFSITE_ACCESS_KEY_ID='${OFFSITE_S3_ACCESS_KEY:-}'"
    echo "export RCLONE_CONFIG_OFFSITE_SECRET_ACCESS_KEY='${OFFSITE_S3_SECRET_KEY:-}'"
  fi
} > /etc/jca-backup.env
chmod 600 /etc/jca-backup.env
exec cron -f
