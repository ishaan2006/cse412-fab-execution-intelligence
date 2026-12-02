#!/usr/bin/env bash
# Start the web app at http://127.0.0.1:5000. Run from this folder.
set -euo pipefail
export PGHOST="${PGHOST:-127.0.0.1}"
export PGUSER="${PGUSER:-$USER}"
export PGDATABASE="${PGDATABASE:-cse412_team27}"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
cd app && exec ../.venv/bin/python app.py
