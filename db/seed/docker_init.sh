#!/bin/bash
set -euo pipefail

OWNER="${LB_DB_OWNER_USER:-postgres}"
DB="${LB_DB_NAME:-leakeybid}"
export PGPASSWORD="${LB_DB_OWNER_PASSWORD:-leakeybid_owner_dev_pw}"

psql_run() {
  psql -v ON_ERROR_STOP=1 -U "$OWNER" -d "$DB" "$@"
}

initdb_run() {
  psql_run -f /db/LeakeyBid_schema.sql
  psql_run \
    -v lb_app_password="${LB_APP_DB_PASSWORD}" \
    -v lb_backoffice_password="${LB_BACKOFFICE_DB_PASSWORD}" \
    -v lb_worker_password="${LB_WORKER_DB_PASSWORD}" \
    -v lb_reporting_password="${LB_REPORTING_DB_PASSWORD}" \
    -v lb_auditor_password="${LB_AUDITOR_DB_PASSWORD}" \
    -f /db/seed/00_logins.sql
  for f in /db/seed/01_reference.sql /db/seed/02_bootstrap.sql; do
    if [ -e "$f" ]; then psql_run -f "$f"; fi
  done
  for f in /db/extensions/*.sql /db/views/*.sql; do
    if [ -e "$f" ]; then psql_run -f "$f"; fi
  done
}

initdb_run
