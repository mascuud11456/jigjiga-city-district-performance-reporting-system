#!/usr/bin/env bash
# JCA-DPRS backups (3-2-1): encrypted (AES-256), local copy + off-site copy.
#
#   backup.sh daily    incremental physical backup (PostgreSQL 17+ pg_basebackup --incremental)
#                      + incremental mirror of MinIO buckets            keep 30 days
#   backup.sh weekly   full physical base backup                        keep 12 weeks
#   backup.sh monthly  full logical dump (pg_dump -Fc, portable)        keep 12 months
#   backup.sh logical  ad-hoc logical dump (used by verify-restore.sh)
#
# Required env: PGHOST PGPORT PGDATABASE, PGUSER=jca_backup (LOGIN REPLICATION BYPASSRLS,
#               member of pg_read_all_data – read-only), PGPASSWORD or ~/.pgpass,
#               BACKUP_DIR, BACKUP_PASSPHRASE_FILE (mode 600)
# Optional env: OFFSITE_REMOTE (mc alias/path, e.g. offsite/jca-backups), MC_SOURCE (mc alias for MinIO)
set -euo pipefail
umask 077

MODE="${1:?usage: backup.sh daily|weekly|monthly|logical}"
BACKUP_DIR="${BACKUP_DIR:?}"
PASSFILE="${BACKUP_PASSPHRASE_FILE:?}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="${BACKUP_DIR}/backup.log"
mkdir -p "$BACKUP_DIR"/{daily,weekly,monthly,logical,minio,manifests}

log() { echo "$(date -u +%FT%TZ) [$MODE] $*" | tee -a "$LOG" >&2; }
fail() { log "FAILED: $*"; [ -n "${ALERT_WEBHOOK:-}" ] && curl -fsS -m 10 -X POST -H 'Content-Type: application/json' \
  -d "{\"text\":\"JCA-DPRS backup $MODE failed: $*\"}" "$ALERT_WEBHOOK" >/dev/null || true; exit 1; }
trap 'rm -f "$BACKUP_DIR"/*/*.part; fail "line $LINENO"' ERR

encrypt() {  # stdin -> encrypted file ($1); AES-256 with integrity protection (MDC)
  gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-file "$PASSFILE" \
      --symmetric --cipher-algo AES256 --compress-algo none -o "$1"
}

checksum() { sha256sum "$1" > "$1.sha256"; }

prune() {  # dir, days
  find "$1" -maxdepth 1 -type f -mtime "+$2" \( -name '*.gpg' -o -name '*.sha256' \) -print -delete | sed 's/^/pruned /' >> "$LOG" || true
}

offsite() {
  if [ -n "${OFFSITE_REMOTE:-}" ]; then
    mc mirror --overwrite --quiet "$BACKUP_DIR/$1" "$OFFSITE_REMOTE/$1" >> "$LOG" 2>&1
    log "off-site copy of $1 synced"
  else
    log "WARNING: OFFSITE_REMOTE not set – off-site copy skipped (3-2-1 rule not met)"
  fi
}

physical() {  # $1 = full|incremental
  local work out
  work="$(mktemp -d "${BACKUP_DIR}/.work.XXXX")"
  if [ "$1" = incremental ]; then
    local last="$BACKUP_DIR/manifests/latest.backup_manifest"
    [ -f "$last" ] || { log "no previous manifest – taking a full backup instead"; rm -rf "$work"; physical full; return; }
    pg_basebackup -D "$work" -Ft -X fetch --checkpoint=fast --incremental="$last" --manifest-checksums=SHA256
    out="$BACKUP_DIR/daily/incr-$STAMP.tar.gpg"
  else
    pg_basebackup -D "$work" -Ft -X fetch --checkpoint=fast --manifest-checksums=SHA256
    out="$BACKUP_DIR/weekly/full-$STAMP.tar.gpg"
  fi
  cp "$work/backup_manifest" "$BACKUP_DIR/manifests/latest.backup_manifest"
  cp "$work/backup_manifest" "$BACKUP_DIR/manifests/$(basename "$out" .tar.gpg).backup_manifest"
  tar -C "$work" -cf - . | encrypt "$out.part"
  mv "$out.part" "$out"
  rm -rf "$work"
  checksum "$out"
  log "physical $1 backup written: $out ($(du -h "$out" | cut -f1))"
}

logical() {  # $1 = target dir
  local out="$BACKUP_DIR/$1/jca_dprs-$STAMP.dump.gpg"
  pg_dump -Fc -Z 6 --no-owner --no-privileges | encrypt "$out.part"
  mv "$out.part" "$out"   # only complete dumps get their final name
  checksum "$out"
  log "logical dump written: $out ($(du -h "$out" | cut -f1))"
  echo "$out"
}

minio_mirror() {
  if [ -n "${MC_SOURCE:-}" ]; then
    # Objects are already AES-256-GCM encrypted by the application; mirror is incremental.
    for b in jca-attachments jca-reports jca-archive; do
      mc mirror --overwrite --quiet "$MC_SOURCE/$b" "$BACKUP_DIR/minio/$b" >> "$LOG" 2>&1
    done
    log "MinIO buckets mirrored"
  fi
}

case "$MODE" in
  daily)   physical incremental; minio_mirror; prune "$BACKUP_DIR/daily" 30; offsite daily; offsite minio ;;
  weekly)  physical full; prune "$BACKUP_DIR/weekly" 84; offsite weekly ;;
  monthly) logical monthly >/dev/null; prune "$BACKUP_DIR/monthly" 366; offsite monthly ;;
  logical) logical logical ;;
  *) fail "unknown mode $MODE" ;;
esac
log "OK"
