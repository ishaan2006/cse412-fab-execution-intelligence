\set ON_ERROR_STOP on
\pset pager off
\pset format aligned
\pset border 1
\pset null '(NULL)'

-- INSERT: create an analysis window as its own run: every c1 event in run
-- 12-18-6-1541 that finishes by time 5,000. The last one ends at 3,696.03;
-- the idle interval from 3,696.03 to 50,000 does not finish by 5,000, so it is
-- excluded. Copies real events and their buffer records.
-- Exercises both FKs and the 1:0..1 buffer relationship.
\echo 'BEGIN_OUTPUT_INSERT'
INSERT INTO simulation_runs (run_id, configuration_name, total_duration)
SELECT '12-18-6-1541-c1-w5000', configuration_name || ' (c1 window)', total_duration
FROM simulation_runs WHERE run_id = '12-18-6-1541';

INSERT INTO machine_state_events
    (run_id, machine_id, source_row, timestamp_start, timestamp_end, phase,
     duration, step_code, processing_time, transport_time)
SELECT '12-18-6-1541-c1-w5000', machine_id, source_row, timestamp_start,
       timestamp_end, phase, duration, step_code, processing_time, transport_time
FROM machine_state_events
WHERE run_id = '12-18-6-1541' AND machine_id = 'c1' AND timestamp_end <= 5000;

INSERT INTO buffer_transitions (event_id, input_tokens, output_tokens)
SELECT w.event_id, b.input_tokens, b.output_tokens
FROM machine_state_events src
JOIN buffer_transitions b ON b.event_id = src.event_id
JOIN machine_state_events w ON w.run_id = '12-18-6-1541-c1-w5000'
     AND w.machine_id = src.machine_id AND w.source_row = src.source_row
WHERE src.run_id = '12-18-6-1541' AND src.machine_id = 'c1';

SELECT r.run_id, r.total_duration,
       count(e.event_id) AS events, count(b.buffer_id) AS buffer_records
FROM simulation_runs r
LEFT JOIN machine_state_events e ON e.run_id = r.run_id
LEFT JOIN buffer_transitions b ON b.event_id = e.event_id
WHERE r.run_id = '12-18-6-1541-c1-w5000'
GROUP BY r.run_id, r.total_duration;
\echo 'END_OUTPUT_INSERT'

-- UPDATE: the copied horizon (50,000) is wrong for the window. Set it to the
-- last copied event end (3,696.03), so utilization is measured over c1's
-- active span only (request 2 denominator).
\echo 'BEGIN_OUTPUT_UPDATE'
SELECT run_id, total_duration AS before_duration
FROM simulation_runs WHERE run_id = '12-18-6-1541-c1-w5000';

UPDATE simulation_runs r
SET total_duration = (SELECT max(e.timestamp_end) FROM machine_state_events e
                      WHERE e.run_id = r.run_id)
WHERE r.run_id = '12-18-6-1541-c1-w5000';

SELECT r.run_id, round(r.total_duration::numeric, 2) AS after_duration,
       round((100 * sum(e.duration) FILTER (WHERE e.phase LIKE 'busy\_%')
              / r.total_duration)::numeric, 2) AS c1_window_utilization_pct
FROM simulation_runs r JOIN machine_state_events e ON e.run_id = r.run_id
WHERE r.run_id = '12-18-6-1541-c1-w5000'
GROUP BY r.run_id, r.total_duration;
\echo 'END_OUTPUT_UPDATE'

-- DELETE: remove the window run; ON DELETE CASCADE removes its events,
-- which in turn removes their buffer records.
\echo 'BEGIN_OUTPUT_DELETE'
DELETE FROM simulation_runs WHERE run_id = '12-18-6-1541-c1-w5000';

SELECT (SELECT count(*) FROM simulation_runs
        WHERE run_id = '12-18-6-1541-c1-w5000') AS runs_left,
       (SELECT count(*) FROM machine_state_events
        WHERE run_id = '12-18-6-1541-c1-w5000') AS events_left,
       (SELECT count(*) FROM buffer_transitions b
        JOIN machine_state_events e USING (event_id)
        WHERE e.run_id = '12-18-6-1541-c1-w5000') AS buffers_left,
       (SELECT count(*) FROM machine_state_events) AS total_events;
\echo 'END_OUTPUT_DELETE'

-- Proposal request 1: rank machines by idle time in run 12-18-6-1541
\echo 'BEGIN_OUTPUT_Q1'
SELECT machine_id, round(sum(duration)::numeric, 2) AS idle_time
FROM machine_state_events
WHERE run_id = '12-18-6-1541' AND phase = 'idle'
GROUP BY machine_id ORDER BY idle_time DESC, machine_id;
\echo 'END_OUTPUT_Q1'

-- Proposal request 2: compare c1 and c2 utilization
-- proposal denominator: MAX(end) - MIN(start)
\echo 'BEGIN_OUTPUT_Q2'
WITH totals AS (
    SELECT machine_id,
           sum(CASE WHEN phase LIKE 'busy\_%' THEN duration ELSE 0 END) AS busy,
           max(timestamp_end) - min(timestamp_start) AS span
    FROM machine_state_events
    WHERE run_id = '12-18-6-1541' AND machine_id IN ('c1', 'c2')
    GROUP BY machine_id
)
SELECT machine_id, round(busy::numeric, 2) AS busy_time,
       round(span::numeric, 2) AS total_span,
       (100 * busy / nullif(span, 0))::numeric(5,2) AS utilization_pct
FROM totals ORDER BY machine_id;
\echo 'END_OUTPUT_Q2'

-- Proposal request 3: transfers above 2.10 units with prior phase
-- LAG before filtering preserves the preceding phase
\echo 'BEGIN_OUTPUT_Q3'
WITH history AS (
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
FROM history WHERE transport_time > 2.10
ORDER BY run_id, machine_id, timestamp_start, event_id;
\echo 'END_OUTPUT_Q3'

-- Proposal request 4: top three steps by average active processing time
-- processingTimeN applies only to busy_N
\echo 'BEGIN_OUTPUT_Q4'
SELECT step_code, count(*)::integer AS processing_events,
       round(avg(processing_time)::numeric, 3) AS avg_processing_time
FROM machine_state_events WHERE phase LIKE 'busy\_%'
GROUP BY step_code ORDER BY avg_processing_time DESC, step_code LIMIT 3;
\echo 'END_OUTPUT_Q4'

-- Proposal request 5: loading intervals with >=3 tokens in i_in
\echo 'BEGIN_OUTPUT_Q5'
SELECT r.run_id, m.machine_id,
       round(e.timestamp_start::numeric, 3) AS loading_time,
       cardinality(b.input_tokens) AS pending_tokens,
       b.input_tokens
FROM simulation_runs r
JOIN machine_state_events e ON e.run_id = r.run_id
JOIN machines m ON m.machine_id = e.machine_id
JOIN buffer_transitions b ON b.event_id = e.event_id
WHERE e.phase = 'loading'
  AND cardinality(b.input_tokens) >= 3
ORDER BY r.run_id, m.machine_id, e.timestamp_start, e.source_row;
\echo 'END_OUTPUT_Q5'
