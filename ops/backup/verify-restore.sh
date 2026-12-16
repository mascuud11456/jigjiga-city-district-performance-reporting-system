#!/usr/bin/env bash
# Automated restore test (run monthly by the backup container and before go-live):
# takes a fresh logical backup, restores it into a scratch database, and checks
# that row counts match and the audit hash chain is intact.
#
# Env: backup role (PGUSER=jca_backup: read-only, BYPASSRLS) for the dump and the
# source counts; RESTORE_PGUSER (default: postgres superuser) for createdb/restore.
set -euo pipefail
RESTORE_PGUSER="${RESTORE_PGUSER:-postgres}"
RESTORE_PGPASSWORD="${RESTORE_PGPASSWORD:-${PGPASSWORD:-}}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRATCH="jca_restore_test_$(date +%s)"
DUMP="$("$HERE/backup.sh" logical)"
PGUSER="$RESTORE_PGUSER" PGPASSWORD="$RESTORE_PGPASSWORD" "$HERE/restore.sh" logical "$DUMP" "$SCRATCH"

q() {
  if [ "$1" = "$PGDATABASE" ]; then psql -X -At -d "$1" -c "$2"
  else PGUSER="$RESTORE_PGUSER" PGPASSWORD="$RESTORE_PGPASSWORD" psql -X -At -d "$1" -c "$2"; fi
}
status=0
for t in submissions_submission submission_value analytics_aggregate analytics_evaluation audit_log \
         catalog_indicator catalog_target accounts_user; do
  a="$(q "$PGDATABASE" "SELECT count(*) FROM $t")"; b="$(q "$SCRATCH" "SELECT count(*) FROM $t")"
  if [ "$a" = "$b" ]; then echo "OK   $t $a rows"; else echo "DIFF $t source=$a restored=$b"; status=1; fi
done
# audit chain: every row's prev_hash equals the previous row's hash
broken="$(q "$SCRATCH" "SELECT count(*) FROM (SELECT prev_hash, lag(hash) OVER (ORDER BY id) AS prev FROM audit_log) s
                       WHERE prev IS NOT NULL AND prev_hash <> prev")"
[ "$broken" = "0" ] && echo "OK   audit hash chain links intact" || { echo "FAIL audit chain ($broken breaks)"; status=1; }
PGUSER="$RESTORE_PGUSER" PGPASSWORD="$RESTORE_PGPASSWORD" dropdb "$SCRATCH"
[ $status -eq 0 ] && echo "RESTORE TEST PASSED" || echo "RESTORE TEST FAILED"
exit $status
