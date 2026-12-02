#!/usr/bin/env bash
# Create the Team 27 database and load it. Run from this folder.
#   ./setup_db.sh          restore from dump/team27_fab.dump (fast)
#   ./setup_db.sh --csv    rebuild from sql/ and the prepared CSVs (same result)
set -euo pipefail
export PGHOST="${PGHOST:-127.0.0.1}"
export PGUSER="${PGUSER:-$USER}"
DB="${PGDATABASE:-cse412_team27}"
dropdb --if-exists "$DB"
createdb "$DB"
if [[ "${1:-}" == "--csv" ]]; then
  psql -X -q -v ON_ERROR_STOP=1 -d "$DB" -f sql/reset.sql
else
  pg_restore --no-owner --no-privileges -d "$DB" dump/team27_fab.dump
fi
psql -X -q -v ON_ERROR_STOP=1 -d "$DB" -f sql/04_verify.sql | tail -1
echo "Database $DB is ready."
