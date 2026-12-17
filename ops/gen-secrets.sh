#!/usr/bin/env bash
# Generate secrets for a new installation. Writes ./secrets/* (mode 600) and prints
# the matching .env lines. Run once on the server; store a sealed offline copy of
# JCA_FILE_ENCRYPTION_KEY and the backup passphrase (e.g. in the Mayor's office safe).
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p secrets
rnd() { openssl rand -base64 "$1" | tr -d '\n/+=' | cut -c1-"$2"; }

[ -f secrets/pg_superuser_password ] && { echo "secrets/ already initialised – refusing to overwrite"; exit 1; }
rnd 48 40 > secrets/pg_superuser_password
APP_PW="$(rnd 48 40)"; printf '%s' "$APP_PW" > secrets/pg_app_password
rnd 48 40 > secrets/pg_backup_password
openssl rand -base64 48 > secrets/backup_passphrase
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=db" \
  -keyout secrets/pg_tls.key -out secrets/pg_tls.crt 2>/dev/null
chmod 600 secrets/*
# The PostgreSQL container runs as uid/gid 999 and must read its passwords and TLS key
# (mounted as Docker secrets with these host permissions). Root in the backup container reads them too.
chown 999:999 secrets/pg_superuser_password secrets/pg_app_password secrets/pg_backup_password \
  secrets/pg_tls.key secrets/pg_tls.crt

cat <<ENV
# ---- paste into .env ----
DJANGO_SECRET_KEY=$(rnd 64 60)
POSTGRES_PASSWORD=$APP_PW
JCA_FILE_ENCRYPTION_KEY=$(openssl rand -base64 32)
ENV
