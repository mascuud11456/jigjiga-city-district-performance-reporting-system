#!/usr/bin/env bash
# First-start initialisation (docker-entrypoint-initdb.d). Roles:
#   jca_app     application: NOSUPERUSER NOBYPASSRLS, owns the schema; FORCE RLS applies to it
#   jca_backup  backups: read-only (pg_read_all_data), BYPASSRLS, REPLICATION
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
CREATE ROLE jca_app LOGIN PASSWORD '$(cat /run/secrets/pg_app_password)' NOSUPERUSER NOBYPASSRLS NOCREATEROLE;
CREATE ROLE jca_backup LOGIN PASSWORD '$(cat /run/secrets/pg_backup_password)' NOSUPERUSER BYPASSRLS REPLICATION;
GRANT pg_read_all_data TO jca_backup;
CREATE DATABASE jca_dprs OWNER jca_app;
REVOKE ALL ON DATABASE jca_dprs FROM PUBLIC;
GRANT CONNECT ON DATABASE jca_dprs TO jca_backup;
SQL
