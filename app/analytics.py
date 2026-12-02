"""The five Phase 1 proposal requests and the KPI helpers.

Each request keeps the exact SQL from sql/03_queries.sql, with the fixed
values (run, machines, thresholds) turned into user parameters. All of them
run on the read-only pool.
"""
from db import query

REQUESTS = {
    "q1": {
        "chart_title": "Idle time by machine",
        "title": "Request 1: Machines with the most idle time",
        "short": "Idle time",
        "question": "Which machines spent the most time idle in a run?",
        "user": "Operations analyst",
        "params": ["run_id"],
        "sql": """SELECT machine_id, round(sum(duration)::numeric, 2) AS idle_time
FROM machine_state_events
WHERE run_id = %(run_id)s AND phase = 'idle'
GROUP BY machine_id ORDER BY idle_time DESC, machine_id""",
    },
    "q2": {
        "chart_title": "Utilization",
        "title": "Request 2: Compare machine utilization",
        "short": "Utilization",
        "question": "How busy was each selected machine over its observed span?",
        "user": "Process engineer",
        "params": ["run_id", "machines"],
        "sql": """WITH totals AS (
    SELECT machine_id,
           sum(CASE WHEN phase LIKE 'busy\\_%%' THEN duration ELSE 0 END) AS busy,
           max(timestamp_end) - min(timestamp_start) AS span
    FROM machine_state_events
    WHERE run_id = %(run_id)s AND machine_id = ANY(%(machines)s)
    GROUP BY machine_id
)
SELECT machine_id, round(busy::numeric, 2) AS busy_time,
       round(span::numeric, 2) AS total_span,
       (100 * busy / nullif(span, 0))::numeric(5,2) AS utilization_pct
FROM totals ORDER BY machine_id""",
    },
    "q3": {
        "chart_title": "",
        "title": "Request 3: Long transfers and the phase before them",
        "short": "Long transfers",
        "question": "Which transport events took longer than a threshold, and what was the machine doing just before?",
        "user": "Maintenance manager",
        "params": ["run_filter", "threshold"],
        "sql": """WITH history AS (
    SELECT run_id, machine_id, event_id, timestamp_start, transport_time,
           lag(phase) OVER (
               PARTITION BY run_id, machine_id
               ORDER BY timestamp_start, source_row
           ) AS prior_phase
    FROM machine_state_events
)
SELECT run_id, machine_id, event_id,
       round(timestamp_start::numeric, 3) AS start_time,
       round(transport_time::numeric, 3) AS transport_time, prior_phase
FROM history WHERE transport_time > %(threshold)s
  AND (%(run_filter)s = '' OR run_id = %(run_filter)s)
ORDER BY run_id, machine_id, timestamp_start, event_id""",
    },
    "q4": {
        "chart_title": "Average processing time by step",
        "title": "Request 4: Slowest process steps",
        "short": "Slowest steps",
        "question": "Which process steps have the highest average processing time?",
        "user": "Process engineer",
        "params": ["top_n"],
        "sql": """SELECT step_code, count(*)::integer AS processing_events,
       round(avg(processing_time)::numeric, 3) AS avg_processing_time
FROM machine_state_events WHERE phase LIKE 'busy\\_%%'
GROUP BY step_code ORDER BY avg_processing_time DESC, step_code LIMIT %(top_n)s""",
    },
    "q5": {
        "chart_title": "",
        "title": "Request 5: Loading with a backed-up input buffer",
        "short": "Buffer backlog",
        "question": "When did a machine start loading while its input buffer held at least N wafer tokens?",
        "user": "Operations analyst",
        "params": ["run_filter", "min_tokens"],
        "sql": """SELECT r.run_id, m.machine_id,
       round(e.timestamp_start::numeric, 3) AS loading_time,
       cardinality(b.input_tokens) AS pending_tokens,
       array_to_string(b.input_tokens, ', ') AS input_tokens
FROM simulation_runs r
JOIN machine_state_events e ON e.run_id = r.run_id
JOIN machines m ON m.machine_id = e.machine_id
JOIN buffer_transitions b ON b.event_id = e.event_id
WHERE e.phase = 'loading'
  AND cardinality(b.input_tokens) >= %(min_tokens)s
  AND (%(run_filter)s = '' OR r.run_id = %(run_filter)s)
ORDER BY r.run_id, m.machine_id, e.timestamp_start, e.source_row""",
    },
}

DEFAULTS = {"run_id": "12-18-6-1541", "machines": ["c1", "c2"], "run_filter": "",
            "threshold": 2.10, "top_n": 3, "min_tokens": 3}


def run_request(key, params):
    spec = REQUESTS[key]
    return query(spec["sql"], params, readonly=True)


def machine_kpis(run_id):
    """Busy, idle, other time and utilization for every machine in a run."""
    return query("""
        SELECT m.machine_id, m.stage_number, m.machine_type,
               coalesce(sum(e.duration) FILTER (WHERE e.phase LIKE 'busy\\_%%'), 0) AS busy,
               coalesce(sum(e.duration) FILTER (WHERE e.phase = 'idle'), 0) AS idle,
               coalesce(sum(e.duration) FILTER (WHERE e.phase NOT LIKE 'busy\\_%%' AND e.phase <> 'idle'), 0) AS other,
               count(e.event_id) AS events,
               max(e.timestamp_end) - min(e.timestamp_start) AS span
        FROM machines m
        LEFT JOIN machine_state_events e ON e.machine_id = m.machine_id AND e.run_id = %(run)s
        GROUP BY m.machine_id, m.stage_number, m.machine_type
        ORDER BY m.machine_id""", {"run": run_id})


def run_summaries():
    return query("""
        SELECT r.run_id, r.configuration_name, r.total_duration, r.loaded_at,
               count(e.event_id) AS events,
               count(DISTINCT e.machine_id) AS machines,
               count(b.buffer_id) AS buffers,
               round((100 * coalesce(sum(e.duration) FILTER (WHERE e.phase LIKE 'busy\\_%%'), 0)
                      / nullif(r.total_duration * nullif(count(DISTINCT e.machine_id), 0), 0))::numeric, 2)
                   AS avg_util_pct
        FROM simulation_runs r
        LEFT JOIN machine_state_events e ON e.run_id = r.run_id
        LEFT JOIN buffer_transitions b ON b.event_id = e.event_id
        GROUP BY r.run_id ORDER BY r.run_id""")


def compute_fab_kpi(machine_id, run_id):
    """Phase 2 KPI tool: idle time, busy time and utilization for one machine in one run."""
    row = query("""
        SELECT coalesce(sum(duration) FILTER (WHERE phase LIKE 'busy\\_%%'), 0) AS busy_time,
               coalesce(sum(duration) FILTER (WHERE phase = 'idle'), 0) AS idle_time,
               coalesce(max(timestamp_end) - min(timestamp_start), 0) AS total_span,
               count(*) AS events
        FROM machine_state_events WHERE machine_id = %s AND run_id = %s""",
                (machine_id, run_id))[0]
    if not row["events"]:
        return {"error": f"No event data found for machine {machine_id} in run {run_id}"}
    span = float(row["total_span"])
    busy = float(row["busy_time"])
    return {
        "machine_id": machine_id, "run_id": run_id,
        "events": row["events"],
        "busy_time": round(busy, 2),
        "total_idle_time": round(float(row["idle_time"]), 2),
        "total_span": round(span, 2),
        "utilization_percentage": round(100.0 * busy / span, 2) if span > 0 else 0.0,
    }


def get_database_schema(table_name=None):
    """Phase 2 schema tool: columns, types, nullability, keys and CHECK constraints."""
    params = {"t": table_name or None}
    cols = query("""
        SELECT table_name, column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = 'public' AND (%(t)s IS NULL OR table_name = %(t)s)
        ORDER BY table_name, ordinal_position""", params)
    cons = query("""
        SELECT c.conrelid::regclass::text AS table_name, c.conname AS name,
               CASE c.contype WHEN 'p' THEN 'PRIMARY KEY' WHEN 'f' THEN 'FOREIGN KEY'
                              WHEN 'u' THEN 'UNIQUE' WHEN 'c' THEN 'CHECK' END AS kind,
               pg_get_constraintdef(c.oid) AS definition
        FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace
        WHERE n.nspname = 'public' AND c.contype IN ('p','f','u','c')
          AND (%(t)s IS NULL OR c.conrelid::regclass::text = %(t)s)
        ORDER BY 1, 3, 2""", params)
    schema = {}
    for c in cols:
        t = schema.setdefault(c["table_name"], {"columns": [], "constraints": []})
        t["columns"].append({k: c[k] for k in ("column_name", "data_type", "is_nullable", "column_default")})
    for c in cons:
        schema.setdefault(c["table_name"], {"columns": [], "constraints": []})["constraints"].append(
            {k: c[k] for k in ("name", "kind", "definition")})
    return schema


def execute_sql_query(sql, limit=500):
    """Phase 2 SQL tool: one read-only statement, capped rows, on the read-only pool."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        return {"error": "Empty query."}
    if ";" in text:
        return {"error": "Only one statement is allowed."}
    first = text.split(None, 1)[0].upper()
    if first not in ("SELECT", "WITH", "EXPLAIN", "VALUES", "TABLE"):
        return {"error": "Only read-only queries (SELECT / WITH) are permitted."}
    rows = query(text, readonly=True)  # the session itself is READ ONLY as a second guard
    truncated = len(rows) > limit
    return {"row_count": len(rows), "truncated": truncated, "rows": rows[:limit]}
