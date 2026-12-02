"""Database access for the Team 27 Fab Execution Intelligence app.

Two connection pools share one PostgreSQL database:
  * the read/write pool serves the CRUD screens;
  * the read-only pool serves analytics and the assistant tools. Its sessions
    are READ ONLY at the connection level and carry a statement timeout, so
    a generated query cannot change data or run forever.
"""
import os
from contextlib import contextmanager

import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor

DB_SETTINGS = {
    "dbname": os.environ.get("PGDATABASE", "cse412_team27"),
    "user": os.environ.get("PGUSER", os.environ.get("USER", "postgres")),
    "host": os.environ.get("PGHOST", "127.0.0.1"),
    "port": int(os.environ.get("PGPORT", "5432")),
}
if os.environ.get("PGPASSWORD"):
    DB_SETTINGS["password"] = os.environ["PGPASSWORD"]

STATEMENT_TIMEOUT_MS = int(os.environ.get("STATEMENT_TIMEOUT_MS", "8000"))

_rw_pool = None
_ro_pool = None


def _pools():
    global _rw_pool, _ro_pool
    if _rw_pool is None:
        _rw_pool = pool.ThreadedConnectionPool(1, 8, **DB_SETTINGS)
        _ro_pool = pool.ThreadedConnectionPool(
            1, 8, options=f"-c statement_timeout={STATEMENT_TIMEOUT_MS} "
                          "-c default_transaction_read_only=on",
            **DB_SETTINGS)
    return _rw_pool, _ro_pool


@contextmanager
def cursor(readonly=False):
    """Yield a dict cursor inside one transaction; commit on success."""
    rw, ro = _pools()
    p = ro if readonly else rw
    conn = p.getconn()
    try:
        if readonly:
            conn.set_session(readonly=True)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        p.putconn(conn)


def query(sql, params=None, readonly=True):
    with cursor(readonly=readonly) as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def query_one(sql, params=None, readonly=True):
    rows = query(sql, params, readonly)
    return rows[0] if rows else None


def execute(sql, params=None):
    """Run a write statement; return the affected row count."""
    with cursor(readonly=False) as cur:
        cur.execute(sql, params)
        return cur.rowcount


def friendly_error(exc):
    """Turn a PostgreSQL error into a sentence a user can act on."""
    if isinstance(exc, psycopg2.Error):
        diag = exc.diag
        code = exc.pgcode or ""
        constraint = diag.constraint_name or ""
        detail = diag.message_detail or ""
        if code == "23503":  # foreign_key_violation
            if constraint == "machine_state_events_machine_id_fkey" and "delete" in (diag.message_primary or ""):
                return ("This machine still has state events, so the database refuses to delete it "
                        "(ON DELETE RESTRICT). Delete or reassign its events first.")
            return f"Foreign key check failed: {detail or diag.message_primary}"
        if code == "23505":
            if constraint == "buffer_transitions_event_id_key":
                return "This event already has a buffer record. Each event can have at most one; edit the existing record instead."
            return f"Duplicate value: {detail or diag.message_primary}"
        if code == "23514":
            return (f"Value rejected by CHECK constraint {constraint}. "
                    + CHECK_HINTS.get(constraint, "Check the allowed values for this field."))
        if code == "23502":
            return f"Missing required value: {diag.column_name or diag.message_primary}"
        if code == "25006":
            return "This connection is read-only; only SELECT queries are allowed here."
        if code == "57014":
            return f"The query took longer than {STATEMENT_TIMEOUT_MS // 1000} seconds and was cancelled."
        if code.startswith("22"):
            return f"Invalid value: {diag.message_primary}"
        return diag.message_primary or str(exc).strip()
    return str(exc)


# Hints for the CHECK constraints in sql/01_schema.sql (PostgreSQL's default names).
CHECK_HINTS = {
    "machines_stage_number_check": "Stage must be 1 or 2.",
    "machines_machine_type_check": "Machine type must be one letter from A to G.",
    "machines_machine_id_check": "Machine ID cannot be blank.",
    "simulation_runs_run_id_check": "Run ID cannot be blank.",
    "simulation_runs_configuration_name_check": "Configuration name cannot be blank.",
    "simulation_runs_total_duration_check": "Total duration must be a positive, finite number.",
    "machine_state_events_check": "End time must be at or after start time.",
    "machine_state_events_check1": "Duration must equal end time minus start time.",
    "machine_state_events_check2": ("Busy phases (busy_1..busy_6) need a step code equal to N and a processing "
                                    "time; other phases must leave both empty."),
    "machine_state_events_check3": "Transport time is required for 'transporting' and must be empty otherwise.",
    "machine_state_events_step_code_check": "Step code must be between 1 and 6.",
    "machine_state_events_source_row_check": "Source row must be a positive whole number.",
    "machine_state_events_timestamp_start_check": "Start time must be zero or positive.",
    "machine_state_events_duration_check": "Duration must be zero or positive.",
    "machine_state_events_phase_check": "Phase must be one of the 11 allowed states.",
    "buffer_transitions_check": "A buffer record needs at least one input token or one output port.",
    "buffer_transitions_output_tokens_check": "Output tokens must be a JSON object such as {\"i_2_out\": [\"Pb0\"]}.",
}
