<p align="center">
  <img src="docs/banner.svg" alt="Fab Execution Intelligence" width="100%">
</p>

<p align="center">
  <b>CSE 412 · Database Management · Fall 2026 · Team 27</b><br>
  Ishaan Dixit · Suprathik Arram · Chaitanya Pillai · Sophia Wang
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-1b6c80?logo=python&logoColor=white">
  <img alt="Flask" src="https://img.shields.io/badge/Flask-3-1b6c80?logo=flask&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-14%2B-1b6c80?logo=postgresql&logoColor=white">
  <img alt="Tests" src="https://img.shields.io/badge/smoke%20tests-passing-1e7b4f">
  <img alt="No JS libraries" src="https://img.shields.io/badge/charts-server--side%20SVG-55595c">
  <a href="https://ishaan2006.github.io/cse412-fab-execution-intelligence/"><img alt="Live demo" src="https://img.shields.io/badge/live%20demo-GitHub%20Pages-0e5a6e?logo=github"></a>
</p>

<p align="center">
  <a href="https://ishaan2006.github.io/cse412-fab-execution-intelligence/"><b>Live demo</b></a> ·
  <a href="https://github.com/ishaan2006/cse412-fab-execution-intelligence/releases/latest"><b>Latest release</b></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#screens">Screens</a> ·
  <a href="#the-five-operational-requests">Requests</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#database-schema">Schema</a> ·
  <a href="docs/user_manual.pdf">User manual</a> ·
  <a href="docs/final_report.pdf">Final report</a>
</p>

---

**Fab Execution Intelligence** is a web application for process engineers, operations analysts and maintenance managers. It runs on a PostgreSQL database of **18 simulation runs** of the Two-Stage Cascade Mini-Fab from the Intel Chip Manufacturing Simulation Dataset: **12 machines**, **11,826 machine state intervals** and **2,544 wafer buffer snapshots**.

You can read and edit every table, see each run as a machine-by-machine state timeline, answer the five operational questions from our proposal, compute machine KPIs, run read-only SQL, and ask questions in plain English through an LLM assistant that can only reach the database through three audited tools.

<p align="center">
  <img src="docs/screenshots/01_dashboard.png" alt="Overview of run 12-18-6-1541" width="100%">
  <br><sub>The overview of run 12-18-6-1541. The sentence under the title is computed from the data: a2 was the busiest machine and d1 and d2 sat idle 99.2% of the run.</sub>
</p>

> **Try it without installing anything:** the [live demo](https://ishaan2006.github.io/cse412-fab-execution-intelligence/) on GitHub Pages has three sample runs preloaded (12-18-6-1541, 27-0-9-1496 and 0-6-0-235): the overview, timelines, every state event and buffer record of those runs, all five operational requests and the schema. It is a read-only snapshot; editing, other filters and the assistant need the full app below.

## Highlights

|  |  |
|---|---|
| **Run timelines** | Every machine gets a lane and every state interval a block: processing in teal, loading and unloading in light teal, transport in amber, setup in grey. Zoom to any window; click a block to open its event. |
| **Full CRUD on all four tables** | Runs, machines, state events and buffer snapshots, with derived fields (duration, step code) computed for you and database rules explained in plain words when a change is refused. |
| **The proposal's five questions** | Each one has its own tab, adjustable parameters, a chart, the exact SQL and CSV export. With the Phase 2 parameters they reproduce the Phase 2 results exactly. |
| **Read-only by construction** | Analytics, tools and the assistant use a separate connection pool whose sessions are `READ ONLY` with an 8 second `statement_timeout`. Even a data-modifying CTE is refused by PostgreSQL. |
| **An assistant you can audit** | The LLM answers only through `get_database_schema`, `execute_sql_query` and `compute_fab_kpi`, and every call with its result is listed under the answer. |
| **Jump anywhere** | The top-bar search opens any event number, run ID or machine. |

## Quick start

**Requirements:** PostgreSQL 14 or newer (tested on 16) with `psql`, `createdb` and `pg_restore` on your PATH, and Python 3.10 or newer.

```sh
git clone https://github.com/ishaan2006/cse412-fab-execution-intelligence.git
cd cse412-fab-execution-intelligence

./setup_db.sh     # creates cse412_team27 from dump/team27_fab.dump and runs the integrity checks
./run_app.sh      # creates .venv on the first run, then serves http://127.0.0.1:5000
```

`./setup_db.sh --csv` rebuilds the same database from `sql/` and the prepared CSVs instead of the dump. Set `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` or `PGDATABASE` if your PostgreSQL is not the local default.

<details>
<summary><b>Turning on the assistant (optional)</b></summary>

The assistant works with any OpenAI-compatible endpoint. By default it uses NVIDIA NIM, as our Phase 2 agent did:

```sh
export LLM_API_KEY=nvapi-...                             # or NVIDIA_API_KEY
export LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b       # optional
export LLM_BASE_URL=https://integrate.api.nvidia.com/v1  # optional
./run_app.sh
```

Every other screen, including the three tools, works without a key.
</details>

## Screens

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/03_run_timeline.png" alt="Run timeline"><br><b>Run timeline.</b> One lane per machine for any time window, with per-machine utilization below.</td>
    <td width="50%"><img src="docs/screenshots/13_events.png" alt="State events"><br><b>State events.</b> Seven filters, 50 rows per page. A dash marks a NULL that does not apply to that phase.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/17_event_detail.png" alt="Event detail"><br><b>Event detail.</b> The interval, its buffer snapshot (wafers waiting in <code>i_in</code>) and the states before and after it.</td>
    <td><img src="docs/screenshots/20_q1.png" alt="Operational requests"><br><b>Operational requests.</b> The five proposal questions with parameters, charts, SQL and CSV export.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/16_event_check_error.png" alt="CHECK constraint message"><br><b>Rules, explained.</b> A busy phase without a processing time breaks a CHECK constraint, and the form says which one.</td>
    <td><img src="docs/screenshots/11_machine_restrict.png" alt="ON DELETE RESTRICT message"><br><b>Referential integrity.</b> A machine with history cannot be deleted (<code>ON DELETE RESTRICT</code>).</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/26_tool_kpi.png" alt="KPI tool"><br><b>KPI and SQL tools.</b> The assistant's three tools, usable directly on a read-only connection.</td>
    <td><img src="docs/screenshots/31_schema.png" alt="Schema"><br><b>Schema.</b> The relational diagram, plus every column and constraint read live from PostgreSQL.</td>
  </tr>
</table>

Every screen is documented step by step, with screenshots, in the **[user manual](docs/user_manual.pdf)**.

## The five operational requests

With the parameters from Phase 2, each request returns exactly the Phase 2 result. `tests_smoke.py` checks all five.

| # | Question | Who asks | Result with the Phase 2 parameters |
|:-:|---|---|---|
| 1 | Which machines spent the most time idle in a run? | Operations analyst | d1 and d2 lead with **49,609.38** units in run 12-18-6-1541 |
| 2 | How busy was each selected machine over its observed span? | Process engineer | c1 and c2 are both at **1.12%** (561.88 busy units of 50,000) |
| 3 | Which transport events took longer than a threshold, and what came just before? | Maintenance manager | **1,606** transfers above 2.10 units, prior phase from a `LAG` window |
| 4 | Which process steps have the highest average processing time? | Process engineer | Steps **5, 1 and 3** (271.363, 235.101, 57.804) |
| 5 | When did a machine load while its input buffer held at least N wafers? | Operations analyst | **424** loading moments with 3 or more wafers waiting (four-table join) |

The Phase 2 `INSERT` / `UPDATE` / `DELETE` example is a feature too: **Analysis window** copies c1's states up to time 5,000 into a new run (90 events, 35 buffer records), sets its horizon to the last copied end (c1 at **15.20%**), and deleting it cascades.

## Architecture

```mermaid
flowchart LR
    U([Browser]) -->|HTTP| F[Flask app<br/>app.py]
    F --> RW[(Read/write pool)]
    F --> RO[(Read-only pool<br/>READ ONLY · 8 s timeout)]
    RW -->|CRUD| PG[(PostgreSQL<br/>cse412_team27)]
    RO -->|5 requests · KPI · SQL · schema| PG
    F --> A[Assistant<br/>assistant.py]
    A -->|tool calls| T{{get_database_schema<br/>execute_sql_query<br/>compute_fab_kpi}}
    T --> RO
    A <-->|OpenAI-compatible API| L[LLM<br/>NVIDIA NIM by default]
```

- **Server-rendered pages** (Flask and Jinja). Charts are SVG drawn in `charts.py`, and the IBM Plex fonts are bundled, so the app needs no internet connection.
- **Every statement is parameterized.** The five requests in `analytics.py` are the Phase 2 queries with their fixed values turned into parameters.
- **Readable errors.** `friendly_error` in `db.py` maps PostgreSQL errors to plain messages by constraint name.

## Database schema

```mermaid
erDiagram
    simulation_runs ||--o{ machine_state_events : generates
    machines ||--o{ machine_state_events : executes
    machine_state_events ||--o| buffer_transitions : has

    simulation_runs {
        varchar run_id PK
        varchar configuration_name
        double total_duration
        timestamp loaded_at
    }
    machines {
        varchar machine_id PK
        smallint stage_number "1 or 2"
        char machine_type "A to G"
    }
    machine_state_events {
        bigserial event_id PK
        varchar run_id FK "ON DELETE CASCADE"
        varchar machine_id FK "ON DELETE RESTRICT"
        integer source_row
        double timestamp_start
        double timestamp_end
        varchar phase
        double duration
        smallint step_code "busy_N only"
        double processing_time "busy_N only"
        double transport_time "transporting only"
    }
    buffer_transitions {
        bigserial buffer_id PK
        bigint event_id FK "UNIQUE, ON DELETE CASCADE"
        text_array input_tokens
        jsonb output_tokens
    }
```

| Table | Rows | Source |
|---|--:|---|
| `simulation_runs` | 18 | Run directories, factory profile, final logical time |
| `machines` | 12 | Physical-machine files and processing-time headers |
| `machine_state_events` | 11,826 | Distinct state intervals from 216 machine CSVs |
| `buffer_transitions` | 2,544 | Non-empty input and output port observations |

## Repository layout

```
app/
  app.py            routes and views
  db.py             connection pools, read-only sessions, friendly errors
  analytics.py      the five requests, KPIs, schema and SQL tools
  assistant.py      LLM tool loop (OpenAI-compatible)
  charts.py         server-side SVG charts and timelines
  templates/        Jinja templates
  static/           stylesheet and bundled IBM Plex fonts
sql/                Phase 2 schema, load, queries, verification and prepared CSVs
dump/               pg_dump of the loaded database (.dump and plain .sql)
docs/
  final_report.pdf  Phase 3 report
  user_manual.pdf   step-by-step manual with screenshots
  demo_script.md    timed script for the 5-minute video
  screenshots/      every screen of the app
tools/
  build_pages.py    renders the static GitHub Pages demo from the real app
tests_smoke.py      end-to-end checks against the database
setup_db.sh         create and verify the database
run_app.sh          create .venv and start the server
```

## Testing

```sh
PGDATABASE=cse412_team27 .venv/bin/python tests_smoke.py
```

The smoke tests check that:

- all five requests and the KPI tool reproduce the Phase 2 numbers;
- the analysis window creates 90 events and 35 buffers at 15.20% and cascades away cleanly;
- invalid runs, machines, events and buffer snapshots are refused with the right message;
- a machine with history cannot be deleted;
- `DELETE`, multi-statement input, a data-modifying CTE and a 20 second query are all refused by the SQL tool.

The tests add and remove their own rows. Run `./setup_db.sh` afterwards for a pristine copy.

## Rebuilding the live demo

The demo is the real app rendered to static HTML for three sample runs. To rebuild it after a change:

```sh
PGDATABASE=cse412_team27 .venv/bin/python tools/build_pages.py site
```

Then publish the `site/` folder to the `gh-pages` branch.

## Data

Intel Chip Manufacturing Simulation Dataset, contributed by Dr. Hessam Sarjoughian (Two-Stage Cascade Mini-Fab configuration). All times are logical simulation time units, not calendar time.

<p align="center"><sub>CSE 412 Team 27 · Arizona State University · Fall 2026</sub></p>
