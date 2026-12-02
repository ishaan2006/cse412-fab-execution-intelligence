"""Smoke tests: proposal results match Phase 2 and CRUD rules hold. Run with the app's PG* env set."""
import re, sys
sys.path.insert(0, "app")
from app import app
import analytics
from db import query_one

c = app.test_client()
def page(url, **kw):
    r = c.post(url, data=kw, follow_redirects=True) if kw else c.get(url, follow_redirects=True)
    assert r.status_code == 200, (url, r.status_code)
    return r.get_data(as_text=True)
def flashes(html): return re.findall(r'class="flash (ok|err)">([^<]*)<', html)

d = analytics.DEFAULTS
q1 = analytics.run_request("q1", d); assert q1[0]["machine_id"] == "d1" and float(q1[0]["idle_time"]) == 49609.38
q2 = analytics.run_request("q2", d); assert [float(r["utilization_pct"]) for r in q2] == [1.12, 1.12]
assert len(analytics.run_request("q3", d)) == 1606
assert [r["step_code"] for r in analytics.run_request("q4", d)] == [5, 1, 3]
assert len(analytics.run_request("q5", d)) == 424
k = analytics.compute_fab_kpi("c1", "12-18-6-1541"); assert k["utilization_percentage"] == 1.12
print("proposal requests match Phase 2: OK")

# window copy = Phase 2 INSERT/UPDATE example
h = page("/runs/12-18-6-1541/copy-window", machine_id="c1", until="5000")
print(flashes(h))
w = query_one("""SELECT r.total_duration, count(e.*) ev, count(b.*) bf FROM simulation_runs r
   JOIN machine_state_events e USING (run_id) LEFT JOIN buffer_transitions b USING (event_id)
   WHERE run_id='12-18-6-1541-c1-w5000' GROUP BY 1""")
assert (w["ev"], w["bf"]) == (90, 35) and round(w["total_duration"], 2) == 3696.03, w
assert "15.20" in h
h = page("/runs/12-18-6-1541-c1-w5000/delete", confirm="1"); print(flashes(h))
assert query_one("SELECT count(*) n FROM machine_state_events")["n"] == 11826

# run CRUD + validation
print(flashes(page("/runs/new", run_id="TEST_RUN", configuration_name="Test", total_duration="-5")))
print(flashes(page("/runs/new", run_id="TEST_RUN", configuration_name="Test", total_duration="100")))
print(flashes(page("/runs/TEST_RUN/edit", configuration_name="Test edited", total_duration="120")))
# machine CRUD + RESTRICT
print(flashes(page("/machines/new", machine_id="h1", stage_number="1", machine_type="Z")))
print(flashes(page("/machines/new", machine_id="h1", stage_number="2", machine_type="B")))
print(flashes(page("/machines/a1/delete", x="1")))
# events: bad then good
print(flashes(page("/events/new", run_id="TEST_RUN", machine_id="h1", phase="busy_2", timestamp_start="0", timestamp_end="10", processing_time="")))
h = page("/events/new", run_id="TEST_RUN", machine_id="h1", phase="busy_2", timestamp_start="0", timestamp_end="10", processing_time="10")
print(flashes(h)); eid = int(re.search(r"Event (\d+) created", h).group(1))
print(flashes(page(f"/events/{eid}/edit", run_id="TEST_RUN", machine_id="h1", phase="transporting", timestamp_start="0", timestamp_end="4", transport_time="4")))
print(flashes(page("/buffers/new", event_id=str(eid), input_text="", output_text="{}")))
print(flashes(page("/buffers/new", event_id=str(eid), input_text="Pb1, Pb2 {Pb3}", output_text='{"i_2_out": ["Pb9"]}')))
print(flashes(page("/buffers/new", event_id=str(eid), input_text="Pb1", output_text="{}")))
assert query_one("SELECT input_tokens FROM buffer_transitions WHERE event_id=%s", (eid,))["input_tokens"] == ["Pb1","Pb2","Pb3"]
print(flashes(page("/machines/h1/delete", x="1")))
print(flashes(page("/runs/TEST_RUN/delete", x="1")))
print(flashes(page("/machines/h1/delete", x="1")))
# read-only tools
for sql in ["DELETE FROM machines", "SELECT 1; DELETE FROM machines",
            "WITH x AS (DELETE FROM buffer_transitions RETURNING 1) SELECT count(*) FROM x",
            "SELECT pg_sleep(20)"]:
    print(sql[:40], "->", analytics.execute_sql_query(sql) if not sql.startswith(("WITH","SELECT pg")) else None)
from db import friendly_error
for sql in ["WITH x AS (DELETE FROM buffer_transitions RETURNING 1) SELECT count(*) FROM x", "SELECT pg_sleep(20)"]:
    try: analytics.execute_sql_query(sql); print("NOT BLOCKED", sql)
    except Exception as e: print(sql[:40], "->", friendly_error(e))
assert query_one("SELECT count(*) n FROM buffer_transitions")["n"] == 2544
print("ALL OK")
