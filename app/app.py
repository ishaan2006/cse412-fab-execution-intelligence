"""Semiconductor Fab Execution Intelligence: Team 27 CSE 412 final application.

Run:  python app.py   (then open http://127.0.0.1:5000)
"""
import csv
import io
import json
import math
import os
import secrets

from flask import (Flask, Response, abort, flash, redirect, render_template,
                   request, session, url_for)

import analytics
import assistant
import charts
from db import execute, friendly_error, query, query_one

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", secrets.token_hex(16))

PHASES = ["idle", "loading", "busy_1", "busy_2", "busy_3", "busy_4", "busy_5", "busy_6",
          "unloading", "transporting", "setup"]
PAGE_SIZE = 50


# ---------- helpers ----------

def runs_list():
    return [r["run_id"] for r in query("SELECT run_id FROM simulation_runs ORDER BY run_id")]


def machines_list():
    return [m["machine_id"] for m in query("SELECT machine_id FROM machines ORDER BY machine_id")]


def opt_float(value, name):
    value = (value or "").strip()
    if value == "":
        return None
    try:
        f = float(value)
    except ValueError:
        raise ValueError(f"{name} must be a number.")
    if math.isnan(f) or math.isinf(f):
        raise ValueError(f"{name} must be a finite number.")
    return f


def req_float(value, name):
    f = opt_float(value, name)
    if f is None:
        raise ValueError(f"{name} is required.")
    return f


@app.template_filter("num")
def fmt_num(v, digits=2):
    if v is None:
        return "n/a"
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    try:
        return f"{float(v):,.{digits}f}"
    except (TypeError, ValueError):
        return v


@app.template_filter("cell")
def fmt_cell(v):
    if v is None:
        return "NULL"
    from decimal import Decimal
    if isinstance(v, Decimal):
        exp = -v.as_tuple().exponent if v.as_tuple().exponent < 0 else 0
        return f"{v:,.{exp}f}"
    if isinstance(v, float):
        return f"{v:,.3f}".rstrip("0").rstrip(".") if abs(v) < 1e15 else str(v)
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}" 
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    return v


@app.context_processor
def inject_globals():
    try:
        shell = query_one("""SELECT (SELECT count(*) FROM simulation_runs) AS runs,
                                    (SELECT count(*) FROM machines) AS machines""")
    except Exception:
        shell = {"runs": "?", "machines": "?"}
    from db import DB_SETTINGS
    shell = dict(shell, db=DB_SETTINGS["dbname"])
    return {"llm_enabled": assistant.enabled(), "phase_colors": charts.PHASE_COLORS, "shell": shell,
            "static_demo": app.config.get("STATIC_DEMO", False)}


@app.route("/go")
def go():
    """Top-bar jump: an event number, a run ID or a machine ID."""
    q = request.args.get("q", "").strip().lstrip("#")
    if not q:
        return redirect(url_for("dashboard"))
    if q.isdigit() and query_one("SELECT 1 AS x FROM machine_state_events WHERE event_id = %s", (int(q),)):
        return redirect(url_for("event_detail", event_id=int(q)))
    if query_one("SELECT 1 AS x FROM simulation_runs WHERE run_id = %s", (q,)):
        return redirect(url_for("run_detail", run_id=q))
    if query_one("SELECT 1 AS x FROM machines WHERE machine_id = %s", (q.lower(),)):
        return redirect(url_for("events", machine=q.lower()))
    match = query_one("SELECT run_id FROM simulation_runs WHERE run_id ILIKE %s ORDER BY run_id LIMIT 1", (f"%{q}%",))
    if match:
        return redirect(url_for("run_detail", run_id=match["run_id"]))
    flash(f"Nothing matches \"{q}\". Try an event number such as 126, a run such as 12-18-6-1541, or a machine such as c1.", "err")
    return redirect(request.referrer or url_for("dashboard"))


@app.errorhandler(Exception)
def handle_db_error(exc):
    from werkzeug.exceptions import HTTPException
    if isinstance(exc, HTTPException):
        return exc
    app.logger.exception(exc)
    return render_template("error.html", message=friendly_error(exc)), 500


# ---------- dashboard ----------

@app.route("/")
def dashboard():
    runs = analytics.run_summaries()
    ids = [r["run_id"] for r in runs]
    run_id = request.args.get("run") or ("12-18-6-1541" if "12-18-6-1541" in ids else (ids[0] if ids else None))
    if run_id not in ids:
        abort(404)
    run = next(r for r in runs if r["run_id"] == run_id)
    kpis = [k for k in analytics.machine_kpis(run_id) if k["events"]]
    for k in kpis:
        k["util"] = 100 * float(k["busy"]) / float(k["span"]) if k["span"] else 0.0
        k["idle_pct"] = 100 * float(k["idle"]) / float(k["span"]) if k["span"] else 0.0
    busiest = max(kpis, key=lambda k: k["util"]) if kpis else None
    idlest = max(kpis, key=lambda k: k["idle_pct"]) if kpis else None
    idle_ties = [k["machine_id"] for k in kpis if idlest and abs(k["idle_pct"] - idlest["idle_pct"]) < 0.005]
    avg_util = sum(k["util"] for k in kpis) / len(kpis) if kpis else 0.0
    t1 = min(5000.0, float(run["total_duration"]))
    events = query("""SELECT event_id, machine_id, phase, timestamp_start, timestamp_end, duration
                      FROM machine_state_events WHERE run_id = %s AND timestamp_start <= %s
                      ORDER BY machine_id, timestamp_start""", (run_id, t1))
    lanes = [k["machine_id"] for k in kpis]
    phase_mix = query("""SELECT CASE WHEN phase LIKE 'busy\\_%%' THEN 'busy' ELSE phase END AS phase,
                                count(*) AS n, sum(duration) AS total
                         FROM machine_state_events WHERE run_id = %s
                         GROUP BY 1 ORDER BY total DESC""", (run_id,))
    machine_time = sum(float(p["total"]) for p in phase_mix) or 1.0
    top_runs = sorted(runs, key=lambda r: -(float(r["avg_util_pct"] or 0)))[:5]
    return render_template("dashboard.html", runs=runs, run=run, run_id=run_id, kpis=kpis, busiest=busiest,
                           idlest=idlest, idle_ties=idle_ties, avg_util=avg_util, t1=t1,
                           util_svg=charts.utilization_bars(kpis),
                           gantt_svg=charts.gantt(events, lanes, 0, t1, width=720),
                           legend=charts.legend_html(), phase_mix=phase_mix, machine_time=machine_time,
                           top_runs=top_runs)


# ---------- runs ----------

@app.route("/runs")
def runs():
    return render_template("runs.html", runs=analytics.run_summaries())


@app.route("/runs/new", methods=["GET", "POST"])
def run_new():
    form = request.form
    if request.method == "POST":
        try:
            execute("""INSERT INTO simulation_runs (run_id, configuration_name, total_duration)
                       VALUES (%s, %s, %s)""",
                    (form["run_id"].strip(), form["configuration_name"].strip(),
                     req_float(form["total_duration"], "Total duration")))
            flash(f"Run {form['run_id'].strip()} created.", "ok")
            return redirect(url_for("run_detail", run_id=form["run_id"].strip()))
        except Exception as exc:
            flash(friendly_error(exc), "err")
    return render_template("run_form.html", run=form or {"configuration_name": "Two-Stage Cascade Mini-Fab",
                                                          "total_duration": "50000"}, mode="new")


@app.route("/runs/<run_id>")
def run_detail(run_id):
    run = query_one("SELECT * FROM simulation_runs WHERE run_id = %s", (run_id,))
    if not run:
        abort(404)
    kpis = analytics.machine_kpis(run_id)
    active = [k["machine_id"] for k in kpis if k["events"]]
    chosen = request.args.getlist("m") or active
    t0 = float(request.args.get("t0") or 0)
    t1 = float(request.args.get("t1") or run["total_duration"])
    events = query("""SELECT event_id, machine_id, phase, timestamp_start, timestamp_end, duration
                      FROM machine_state_events WHERE run_id = %s AND machine_id = ANY(%s)
                        AND timestamp_end >= %s AND timestamp_start <= %s
                      ORDER BY machine_id, timestamp_start""", (run_id, chosen, t0, t1))
    return render_template("run_detail.html", run=run, kpis=kpis, active=active, chosen=chosen,
                           t0=t0, t1=t1, util_svg=charts.utilization_bars(kpis, width=560),
                           gantt_svg=charts.gantt(events, chosen, t0, t1, width=1040), legend=charts.legend_html())


@app.route("/runs/<run_id>/edit", methods=["GET", "POST"])
def run_edit(run_id):
    run = query_one("SELECT * FROM simulation_runs WHERE run_id = %s", (run_id,))
    if not run:
        abort(404)
    if request.method == "POST":
        try:
            execute("""UPDATE simulation_runs SET configuration_name = %s, total_duration = %s
                       WHERE run_id = %s""",
                    (request.form["configuration_name"].strip(),
                     req_float(request.form["total_duration"], "Total duration"), run_id))
            flash(f"Run {run_id} updated.", "ok")
            return redirect(url_for("run_detail", run_id=run_id))
        except Exception as exc:
            flash(friendly_error(exc), "err")
            run = dict(run, **request.form)
    span = query_one("SELECT max(timestamp_end) AS last_end FROM machine_state_events WHERE run_id = %s", (run_id,))
    return render_template("run_form.html", run=run, mode="edit", last_end=span["last_end"])


@app.route("/runs/<run_id>/delete", methods=["GET", "POST"])
def run_delete(run_id):
    impact = query_one("""SELECT (SELECT count(*) FROM machine_state_events WHERE run_id = %(r)s) AS events,
        (SELECT count(*) FROM buffer_transitions b JOIN machine_state_events e USING (event_id)
         WHERE e.run_id = %(r)s) AS buffers,
        (SELECT count(*) FROM simulation_runs WHERE run_id = %(r)s) AS exists""", {"r": run_id})
    if not impact["exists"]:
        abort(404)
    if request.method == "POST":
        execute("DELETE FROM simulation_runs WHERE run_id = %s", (run_id,))
        flash(f"Run {run_id} deleted. ON DELETE CASCADE removed {impact['events']:,} events and "
              f"{impact['buffers']:,} buffer records.", "ok")
        return redirect(url_for("runs"))
    return render_template("confirm_delete.html", what=f"run {run_id}",
                           detail=f"This also deletes {impact['events']:,} state events and {impact['buffers']:,} "
                                  "buffer records through ON DELETE CASCADE.",
                           back=url_for("run_detail", run_id=run_id))


@app.route("/runs/<run_id>/copy-window", methods=["POST"])
def run_copy_window(run_id):
    """Phase 2 INSERT example as a feature: copy one machine's events up to a time into a new analysis run."""
    machine = request.form["machine_id"]
    until = req_float(request.form["until"], "End time")
    new_id = f"{run_id}-{machine}-w{until:g}"
    try:
        from db import cursor
        with cursor() as cur:
            cur.execute("""INSERT INTO simulation_runs (run_id, configuration_name, total_duration)
                           SELECT %s, configuration_name || ' (' || %s || ' window)', total_duration
                           FROM simulation_runs WHERE run_id = %s""", (new_id, machine, run_id))
            cur.execute("""INSERT INTO machine_state_events (run_id, machine_id, source_row, timestamp_start,
                               timestamp_end, phase, duration, step_code, processing_time, transport_time)
                           SELECT %s, machine_id, source_row, timestamp_start, timestamp_end, phase, duration,
                                  step_code, processing_time, transport_time
                           FROM machine_state_events
                           WHERE run_id = %s AND machine_id = %s AND timestamp_end <= %s""",
                        (new_id, run_id, machine, until))
            n_events = cur.rowcount
            cur.execute("""INSERT INTO buffer_transitions (event_id, input_tokens, output_tokens)
                           SELECT w.event_id, b.input_tokens, b.output_tokens
                           FROM machine_state_events src
                           JOIN buffer_transitions b ON b.event_id = src.event_id
                           JOIN machine_state_events w ON w.run_id = %s AND w.machine_id = src.machine_id
                                AND w.source_row = src.source_row
                           WHERE src.run_id = %s AND src.machine_id = %s""", (new_id, run_id, machine))
            n_buf = cur.rowcount
            cur.execute("""UPDATE simulation_runs SET total_duration =
                               coalesce((SELECT max(timestamp_end) FROM machine_state_events WHERE run_id = %s),
                                        total_duration)
                           WHERE run_id = %s""", (new_id, new_id))
        flash(f"Created analysis run {new_id} with {n_events:,} events and {n_buf:,} buffer records; "
              "its total duration was set to the last copied event end.", "ok")
        return redirect(url_for("run_detail", run_id=new_id))
    except Exception as exc:
        flash(friendly_error(exc), "err")
        return redirect(url_for("run_detail", run_id=run_id))


# ---------- machines ----------

@app.route("/machines")
def machines():
    rows = query("""SELECT m.*, count(e.event_id) AS events, count(DISTINCT e.run_id) AS runs,
                           coalesce(sum(e.duration) FILTER (WHERE e.phase LIKE 'busy\\_%%'), 0) AS busy
                    FROM machines m LEFT JOIN machine_state_events e USING (machine_id)
                    GROUP BY m.machine_id ORDER BY m.stage_number, m.machine_id""")
    return render_template("machines.html", machines=rows)


@app.route("/machines/new", methods=["GET", "POST"])
@app.route("/machines/<machine_id>/edit", methods=["GET", "POST"])
def machine_form(machine_id=None):
    current = None
    if machine_id:
        current = query_one("SELECT * FROM machines WHERE machine_id = %s", (machine_id,))
        if not current:
            abort(404)
    if request.method == "POST":
        f = request.form
        try:
            stage = int(f["stage_number"])
            mtype = f["machine_type"].strip().upper()
            if machine_id:
                execute("UPDATE machines SET stage_number = %s, machine_type = %s WHERE machine_id = %s",
                        (stage, mtype, machine_id))
                flash(f"Machine {machine_id} updated.", "ok")
            else:
                execute("INSERT INTO machines (machine_id, stage_number, machine_type) VALUES (%s, %s, %s)",
                        (f["machine_id"].strip(), stage, mtype))
                flash(f"Machine {f['machine_id'].strip()} created.", "ok")
            return redirect(url_for("machines"))
        except Exception as exc:
            flash(friendly_error(exc), "err")
            current = dict(current or {}, **f)
    return render_template("machine_form.html", m=current or {"stage_number": 1, "machine_type": "A"},
                           mode="edit" if machine_id else "new")


@app.route("/machines/<machine_id>/delete", methods=["POST"])
def machine_delete(machine_id):
    try:
        execute("DELETE FROM machines WHERE machine_id = %s", (machine_id,))
        flash(f"Machine {machine_id} deleted.", "ok")
    except Exception as exc:
        flash(friendly_error(exc), "err")
    return redirect(url_for("machines"))


# ---------- events ----------

def event_filters():
    a = request.args
    where, params = [], {}
    if a.get("run"):
        where.append("e.run_id = %(run)s"); params["run"] = a["run"]
    if a.get("machine"):
        where.append("e.machine_id = %(machine)s"); params["machine"] = a["machine"]
    if a.get("phase"):
        if a["phase"] == "busy":
            where.append("e.phase LIKE 'busy\\_%%'")
        else:
            where.append("e.phase = %(phase)s"); params["phase"] = a["phase"]
    if a.get("t0"):
        where.append("e.timestamp_end >= %(t0)s"); params["t0"] = float(a["t0"])
    if a.get("t1"):
        where.append("e.timestamp_start <= %(t1)s"); params["t1"] = float(a["t1"])
    if a.get("min_dur"):
        where.append("e.duration >= %(min_dur)s"); params["min_dur"] = float(a["min_dur"])
    if a.get("has_buffer") == "1":
        where.append("b.buffer_id IS NOT NULL")
    return ("WHERE " + " AND ".join(where)) if where else "", params


@app.route("/events")
def events():
    where, params = event_filters()
    page = max(int(request.args.get("page", 1)), 1)
    params.update(limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
    total = query_one(f"""SELECT count(*) AS n FROM machine_state_events e
                          LEFT JOIN buffer_transitions b USING (event_id) {where}""", params)["n"]
    rows = query(f"""SELECT e.*, b.buffer_id FROM machine_state_events e
                     LEFT JOIN buffer_transitions b USING (event_id) {where}
                     ORDER BY e.run_id, e.machine_id, e.timestamp_start, e.source_row
                     LIMIT %(limit)s OFFSET %(offset)s""", params)
    args = {k: v for k, v in request.args.items() if k != "page"}
    return render_template("events.html", rows=rows, total=total, page=page,
                           pages=max(1, math.ceil(total / PAGE_SIZE)), args=args,
                           runs=runs_list(), machines=machines_list(), phases=PHASES)


@app.route("/events/<int:event_id>")
def event_detail(event_id):
    e = query_one("""SELECT e.*, m.stage_number, m.machine_type FROM machine_state_events e
                     JOIN machines m USING (machine_id) WHERE event_id = %s""", (event_id,))
    if not e:
        abort(404)
    buf = query_one("SELECT * FROM buffer_transitions WHERE event_id = %s", (event_id,))
    neighbors = query("""SELECT event_id, phase, timestamp_start, timestamp_end, duration FROM (
            SELECT event_id, phase, timestamp_start, timestamp_end, duration,
                   lag(event_id) OVER w AS prev_id, lead(event_id) OVER w AS next_id
            FROM machine_state_events WHERE run_id = %(r)s AND machine_id = %(m)s
            WINDOW w AS (ORDER BY timestamp_start, source_row)) t
        WHERE event_id = %(id)s OR prev_id = %(id)s OR next_id = %(id)s
        ORDER BY timestamp_start""", {"r": e["run_id"], "m": e["machine_id"], "id": event_id})
    return render_template("event_detail.html", e=e, buf=buf, neighbors=neighbors)


def event_values(f):
    phase = f["phase"]
    start = req_float(f["timestamp_start"], "Start time")
    end = req_float(f["timestamp_end"], "End time")
    step = int(phase.split("_")[1]) if phase.startswith("busy_") else None
    return {
        "run_id": f["run_id"], "machine_id": f["machine_id"],
        "source_row": int(f["source_row"]) if f.get("source_row", "").strip() else None,
        "timestamp_start": start, "timestamp_end": end, "phase": phase,
        "duration": end - start, "step_code": step,
        "processing_time": opt_float(f.get("processing_time"), "Processing time"),
        "transport_time": opt_float(f.get("transport_time"), "Transport time"),
    }


@app.route("/events/new", methods=["GET", "POST"])
@app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
def event_form(event_id=None):
    current = None
    if event_id:
        current = query_one("SELECT * FROM machine_state_events WHERE event_id = %s", (event_id,))
        if not current:
            abort(404)
    if request.method == "POST":
        try:
            v = event_values(request.form)
            if v["source_row"] is None:
                v["source_row"] = query_one("""SELECT coalesce(max(source_row), 0) + 1 AS n FROM machine_state_events
                                               WHERE run_id = %s AND machine_id = %s""",
                                            (v["run_id"], v["machine_id"]))["n"]
            cols = list(v)
            if event_id:
                sets = ", ".join(f"{c} = %({c})s" for c in cols)
                execute(f"UPDATE machine_state_events SET {sets} WHERE event_id = %(event_id)s",
                        dict(v, event_id=event_id))
                flash(f"Event {event_id} updated.", "ok")
                return redirect(url_for("event_detail", event_id=event_id))
            new = query_one(f"""INSERT INTO machine_state_events ({", ".join(cols)})
                                VALUES ({", ".join(f"%({c})s" for c in cols)}) RETURNING event_id""",
                            v, readonly=False)
            flash(f"Event {new['event_id']} created.", "ok")
            return redirect(url_for("event_detail", event_id=new["event_id"]))
        except Exception as exc:
            flash(friendly_error(exc), "err")
            current = dict(current or {}, **request.form.to_dict())
    if not current:
        current = {"run_id": request.args.get("run", ""), "machine_id": request.args.get("machine", ""),
                   "phase": "idle"}
    return render_template("event_form.html", e=current, mode="edit" if event_id else "new",
                           runs=runs_list(), machines=machines_list(), phases=PHASES)


@app.route("/events/<int:event_id>/delete", methods=["POST"])
def event_delete(event_id):
    e = query_one("SELECT run_id, machine_id FROM machine_state_events WHERE event_id = %s", (event_id,))
    if not e:
        abort(404)
    n = execute("DELETE FROM machine_state_events WHERE event_id = %s", (event_id,))
    flash(f"Event {event_id} deleted ({n} row; its buffer record, if any, was removed by CASCADE).", "ok")
    return redirect(url_for("events", run=e["run_id"], machine=e["machine_id"]))


# ---------- buffers ----------

@app.route("/buffers")
def buffers():
    a = request.args
    where, params = ["TRUE"], {}
    if a.get("run"):
        where.append("e.run_id = %(run)s"); params["run"] = a["run"]
    if a.get("machine"):
        where.append("e.machine_id = %(machine)s"); params["machine"] = a["machine"]
    if a.get("min_tokens"):
        where.append("cardinality(b.input_tokens) >= %(mt)s"); params["mt"] = int(a["min_tokens"])
    if a.get("token"):
        where.append("(%(tok)s = ANY(b.input_tokens) OR b.output_tokens::text LIKE %(tokl)s)")
        params["tok"] = a["token"]; params["tokl"] = f'%"{a["token"]}"%'
    page = max(int(a.get("page", 1)), 1)
    w = " AND ".join(where)
    total = query_one(f"""SELECT count(*) AS n FROM buffer_transitions b
                          JOIN machine_state_events e USING (event_id) WHERE {w}""", params)["n"]
    rows = query(f"""SELECT b.*, e.run_id, e.machine_id, e.phase, e.timestamp_start
                     FROM buffer_transitions b JOIN machine_state_events e USING (event_id)
                     WHERE {w} ORDER BY b.buffer_id LIMIT {PAGE_SIZE} OFFSET {(page - 1) * PAGE_SIZE}""", params)
    args = {k: v for k, v in a.items() if k != "page"}
    return render_template("buffers.html", rows=rows, total=total, page=page,
                           pages=max(1, math.ceil(total / PAGE_SIZE)), args=args,
                           runs=runs_list(), machines=machines_list())


def parse_tokens(text):
    return [t.strip().strip("{}") for t in text.replace(",", " ").split() if t.strip().strip("{}")]


@app.route("/buffers/new", methods=["GET", "POST"])
@app.route("/buffers/<int:buffer_id>/edit", methods=["GET", "POST"])
def buffer_form(buffer_id=None):
    current = None
    if buffer_id:
        current = query_one("SELECT * FROM buffer_transitions WHERE buffer_id = %s", (buffer_id,))
        if not current:
            abort(404)
        current = dict(current, input_text=" ".join(current["input_tokens"]),
                       output_text=json.dumps(current["output_tokens"]))
    if request.method == "POST":
        f = request.form
        try:
            tokens = parse_tokens(f.get("input_text", ""))
            out_text = f.get("output_text", "").strip() or "{}"
            try:
                out = json.loads(out_text)
            except json.JSONDecodeError:
                raise ValueError('Output tokens must be JSON, for example {"i_2_out": ["Pb0", "Pb1"]}.')
            if buffer_id:
                execute("UPDATE buffer_transitions SET input_tokens = %s, output_tokens = %s::jsonb WHERE buffer_id = %s",
                        (tokens, json.dumps(out), buffer_id))
                flash(f"Buffer record {buffer_id} updated.", "ok")
                return redirect(url_for("event_detail", event_id=current["event_id"]))
            event_id = int(f["event_id"])
            execute("INSERT INTO buffer_transitions (event_id, input_tokens, output_tokens) VALUES (%s, %s, %s::jsonb)",
                    (event_id, tokens, json.dumps(out)))
            flash(f"Buffer record added to event {event_id}.", "ok")
            return redirect(url_for("event_detail", event_id=event_id))
        except Exception as exc:
            flash(friendly_error(exc), "err")
            current = dict(current or {}, **f.to_dict())
    if not current:
        current = {"event_id": request.args.get("event_id", ""), "input_text": "", "output_text": "{}"}
    return render_template("buffer_form.html", b=current, mode="edit" if buffer_id else "new")


@app.route("/buffers/<int:buffer_id>/delete", methods=["POST"])
def buffer_delete(buffer_id):
    b = query_one("SELECT event_id FROM buffer_transitions WHERE buffer_id = %s", (buffer_id,))
    if not b:
        abort(404)
    execute("DELETE FROM buffer_transitions WHERE buffer_id = %s", (buffer_id,))
    flash(f"Buffer record {buffer_id} deleted; event {b['event_id']} is kept (the snapshot is optional).", "ok")
    return redirect(url_for("event_detail", event_id=b["event_id"]))


# ---------- analytics ----------

def analytics_params():
    a = request.args
    d = analytics.DEFAULTS
    return {
        "run_id": a.get("run_id", d["run_id"]),
        "machines": a.getlist("machines") or d["machines"],
        "run_filter": a.get("run_filter", d["run_filter"]),
        "threshold": float(a.get("threshold") or d["threshold"]),
        "top_n": max(1, min(int(a.get("top_n") or d["top_n"]), 6)),
        "min_tokens": max(0, int(a.get("min_tokens") or d["min_tokens"])),
    }


@app.route("/analytics")
def analytics_page():
    key = request.args.get("q", "q1")
    if key not in analytics.REQUESTS:
        abort(404)
    p = analytics_params()
    rows, error = [], None
    try:
        rows = analytics.run_request(key, p)
    except Exception as exc:
        error = friendly_error(exc)
    chart = ""
    if key == "q1":
        chart = charts.bar_chart(rows, "machine_id", "idle_time", width=560)
    elif key == "q2":
        chart = charts.bar_chart(rows, "machine_id", "utilization_pct", suffix="%", floor=10.0, width=560)
    elif key == "q4":
        chart = charts.bar_chart([dict(r, label=f"step {r['step_code']}") for r in rows], "label",
                                 "avg_processing_time", width=560)
    shown = rows[:300]
    return render_template("analytics.html", key=key, spec=analytics.REQUESTS[key], specs=analytics.REQUESTS,
                           p=p, rows=shown, total=len(rows), error=error, chart=chart,
                           numeric={"idle_time", "busy_time", "total_span", "utilization_pct", "start_time", "transport_time",
                                    "step_code", "processing_events", "avg_processing_time", "loading_time", "pending_tokens", "event_id"},
                           runs=runs_list(), machines=machines_list(),
                           export_url=url_for("analytics_export", **request.args.to_dict(flat=False)))


@app.route("/analytics/export.csv")
def analytics_export():
    key = request.args.get("q", "q1")
    if key not in analytics.REQUESTS:
        abort(404)
    rows = analytics.run_request(key, analytics_params())
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=team27_{key}.csv"})


# ---------- assistant and tools ----------

@app.route("/assistant", methods=["GET", "POST"])
def assistant_page():
    history = session.get("chat", [])
    trace = session.get("trace", [])
    if request.method == "POST":
        if request.form.get("clear"):
            session["chat"], session["trace"] = [], []
            return redirect(url_for("assistant_page"))
        question = request.form.get("question", "").strip()
        if question:
            if not assistant.enabled():
                flash("The assistant needs an LLM API key (set LLM_API_KEY or NVIDIA_API_KEY). "
                      "The three tools below work without one.", "err")
            else:
                try:
                    answer, trace = assistant.ask(history, question)
                    history = (history + [{"role": "user", "content": question},
                                          {"role": "assistant", "content": answer}])[-12:]
                    session["chat"] = history
                    session["trace"] = json.loads(json.dumps(trace, default=str))[-6:]
                    for t in session["trace"]:  # keep the cookie small
                        r = t["result"]
                        if isinstance(r, dict) and "rows" in r:
                            r["rows"] = r["rows"][:10]
                except Exception as exc:
                    flash(f"The LLM request failed: {exc}", "err")
            return redirect(url_for("assistant_page"))
    return render_template("assistant.html", history=history, trace=session.get("trace", []),
                           runs=runs_list(), machines=machines_list(), model=assistant.MODEL)


@app.route("/tools", methods=["GET", "POST"])
def tools_page():
    tool = request.values.get("tool", "kpi")
    result, error, sql_text = None, None, request.values.get("sql", "")
    form = request.values
    try:
        if request.method == "POST" or form.get("run") or tool in ("kpi", "schema"):
            if tool == "kpi":
                result = analytics.compute_fab_kpi(form.get("machine_id", "c1"), form.get("run_id", "12-18-6-1541"))
            elif tool == "sql":
                result = analytics.execute_sql_query(sql_text)
            elif tool == "schema":
                result = analytics.get_database_schema(form.get("table_name") or None)
    except Exception as exc:
        error = friendly_error(exc)
    if isinstance(result, dict) and "error" in result:
        error, result = result["error"], None
    return render_template("tools.html", tool=tool, result=result, error=error, sql=sql_text, f=form,
                           runs=runs_list(), machines=machines_list())


@app.route("/schema")
def schema_page():
    return render_template("schema.html", schema=analytics.get_database_schema())


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG") == "1")
