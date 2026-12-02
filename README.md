# Semiconductor Fab Execution Intelligence (CSE 412, Team 27)

A web application over the PostgreSQL database from Phase 2. It stores machine state
intervals and wafer buffer records from 18 runs of a two-stage semiconductor factory
simulation (Intel Chip Manufacturing Simulation Dataset, Two-Stage Cascade Mini-Fab).

Team: Ishaan Dixit, Suprathik Arram, Chaitanya Pillai, Sophia Wang

## What it does

| Screen | Purpose |
|---|---|
| Overview | One run's finding, KPIs, machine state timeline, utilization by machine, time by state, busiest runs |
| Simulation runs | List, create, edit, delete (cascade), state timeline per run, analysis-window copy |
| Machines | List, create, edit, delete (blocked by ON DELETE RESTRICT when the machine has events) |
| State events | Filter by run, machine, phase, time range, duration; create, edit, delete |
| Buffer records | Filter by run, machine, token count, wafer token; add, edit, delete per event |
| Operational requests | The five proposal requests with editable parameters, charts, SQL and CSV export |
| Ask the assistant | Natural-language questions answered by an LLM through the three tools below |
| KPI and SQL tools | `compute_fab_kpi`, read-only `execute_sql_query`, `get_database_schema` |
| Schema | Relational diagram plus every column and constraint, read live from PostgreSQL |

The top-bar search jumps to any event number, run or machine. Analytics, tools and the assistant use a separate connection pool whose sessions are
READ ONLY with an 8 second statement timeout. Constraint violations are shown as plain
messages (for example, deleting a machine that has events).

## Requirements

* PostgreSQL 14 or newer (tested on 16), with `psql`, `createdb` and `pg_restore` on PATH
* Python 3.10 or newer

## Run it

```sh
./setup_db.sh        # creates database cse412_team27 from dump/team27_fab.dump
./run_app.sh         # creates .venv on first run, then serves http://127.0.0.1:5000
```

`./setup_db.sh --csv` rebuilds the same database from `sql/` and the prepared CSVs instead.
Set `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` or `PGDATABASE` if your PostgreSQL differs.

### Assistant (optional)

The assistant needs an OpenAI-compatible endpoint. By default it uses NVIDIA NIM, as in Phase 2:

```sh
export LLM_API_KEY=nvapi-...                       # or NVIDIA_API_KEY
export LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b # optional
export LLM_BASE_URL=https://integrate.api.nvidia.com/v1  # optional
./run_app.sh
```

Every other screen, including the three tools, works without a key.

## Files

```
app/              Flask application (app.py, db.py, analytics.py, assistant.py, charts.py, templates/, static/)
sql/              Phase 2 schema, load, queries, verification and prepared CSVs
dump/             pg_dump of the loaded database (.dump custom format and plain .sql)
docs/             final_report.pdf, user_manual.pdf (with .tex sources), demo_script.md, screenshots/
tests_smoke.py    Checks that the five requests reproduce the Phase 2 results and that CRUD rules hold
```

## Tests

```sh
PGDATABASE=cse412_team27 .venv/bin/python tests_smoke.py
```

It creates and removes its own test rows; run `./setup_db.sh` afterwards for a pristine copy.
