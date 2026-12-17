#!/usr/bin/env bash
# Restore JCA-DPRS from an encrypted backup.
#
#   restore.sh logical  <file.dump.gpg>  <target_db>     restore a logical dump into a NEW database
#   restore.sh physical <data_dir> <full.tar.gpg> [incr-1.tar.gpg ...]
#        rebuild a data directory from a full backup plus incrementals (pg_combinebackup, PG 17+);
#        then point the postgres container at <data_dir> and start it.
#
# Stored files (attachments, report files, archives) are copied every night to
# /backups/objects (already encrypted by the application). To restore them, stop the
# stack and copy them back into the "objectdata" volume, e.g.:
#   docker compose run --rm --no-deps --entrypoint rsync \
#     -v jca-dprs_objectdata:/restore backup -a /backups/objects/ /restore/
#
# Env: BACKUP_PASSPHRASE_FILE, and for logical restores PGHOST/PGPORT/PGUSER (a role with CREATEDB).
set -euo pipefail
umask 077
PASSFILE="${BACKUP_PASSPHRASE_FILE:?}"

decrypt() { gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$PASSFILE" -d "$1"; }

verify_sum() {
  if [ -f "$1.sha256" ]; then (cd "$(dirname "$1")" && sha256sum -c --quiet "$(basename "$1").sha256") \
    || { echo "checksum mismatch for $1" >&2; exit 1; }; fi
}

case "${1:-}" in
  logical)
    file="${2:?dump file}"; db="${3:?target database}"
    verify_sum "$file"
    createdb "$db"
    decrypt "$file" | pg_restore --no-owner --no-privileges --exit-on-error -d "$db"
    echo "restored $file into database $db"
    ;;
  physical)
    target="${2:?data dir}"; shift 2
    [ ! -e "$target" ] || { echo "$target exists – refusing to overwrite" >&2; exit 1; }
    work="$(mktemp -d)"; parts=()
    for f in "$@"; do
      verify_sum "$f"
      d="$work/$(basename "$f" .tar.gpg)"; mkdir -p "$d"
      decrypt "$f" | tar -C "$d" -xf -
      (cd "$d" && tar -xf base.tar && rm base.tar && mkdir -p pg_wal && tar -C pg_wal -xf pg_wal.tar && rm pg_wal.tar)
      parts+=("$d")
    done
    if [ "${#parts[@]}" -eq 1 ]; then mv "${parts[0]}" "$target"; else pg_combinebackup -o "$target" "${parts[@]}"; fi
    chmod 700 "$target"; rm -rf "$work"
    echo "data directory rebuilt in $target"
    ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
