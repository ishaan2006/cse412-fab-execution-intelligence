\set ON_ERROR_STOP on
-- run psql from the project root for relative CSV paths
-- Staging tables hold the prepared CSV text; INSERT ... SELECT casts each
-- value to its final relational type.
BEGIN;
CREATE TEMP TABLE stage_runs (
    run_id varchar(64), configuration_name varchar(128), total_duration double precision
) ON COMMIT DROP;
CREATE TEMP TABLE stage_machines (
    machine_id varchar(32), stage_number smallint, machine_type char(1)
) ON COMMIT DROP;
CREATE TEMP TABLE stage_events (
    run_id varchar(64), machine_id varchar(32), source_row integer,
    timestamp_start double precision, timestamp_end double precision,
    phase varchar(32), duration double precision, step_code varchar(32),
    processing_time double precision, transport_time double precision,
    input_tokens text, output_tokens text
) ON COMMIT DROP;
\copy stage_runs FROM 'sql/data/runs.csv' WITH (FORMAT csv, HEADER true)
\copy stage_machines FROM 'sql/data/machines.csv' WITH (FORMAT csv, HEADER true)
\copy stage_events FROM 'sql/data/events.csv' WITH (FORMAT csv, HEADER true, FORCE_NOT_NULL (input_tokens, output_tokens))

-- Run horizons are 50,000 units; round away float noise such as 49999.99999999999
INSERT INTO simulation_runs (run_id, configuration_name, total_duration)
SELECT run_id, configuration_name, round(total_duration::numeric, 6)::double precision
FROM stage_runs ORDER BY run_id;

INSERT INTO machines SELECT * FROM stage_machines ORDER BY machine_id;

-- 'N/A' and placeholder zeros in the prepared CSV become NULL (not applicable)
INSERT INTO machine_state_events
    (run_id, machine_id, source_row, timestamp_start, timestamp_end, phase,
     duration, step_code, processing_time, transport_time)
SELECT run_id, machine_id, source_row, timestamp_start, timestamp_end, phase, duration,
       nullif(step_code, 'N/A')::smallint,
       CASE WHEN phase LIKE 'busy\_%' THEN processing_time END,
       CASE WHEN phase = 'transporting' THEN transport_time END
FROM stage_events ORDER BY run_id, machine_id, timestamp_start, source_row;

-- Token text "{Pb0} {Pb1}" becomes text[] {Pb0,Pb1};
-- output {"i_2_out": "{Pb0} {Pb1}"} becomes jsonb {"i_2_out": ["Pb0", "Pb1"]}
INSERT INTO buffer_transitions (event_id, input_tokens, output_tokens)
SELECT e.event_id,
       ARRAY(SELECT m[1] FROM regexp_matches(s.input_tokens, '\{([^}]*)\}', 'g') AS m),
       (SELECT coalesce(jsonb_object_agg(port, to_jsonb(ARRAY(
                   SELECT m[1] FROM regexp_matches(tokens, '\{([^}]*)\}', 'g') AS m))),
               '{}'::jsonb)
        FROM jsonb_each_text(s.output_tokens::jsonb) AS o(port, tokens))
FROM stage_events s JOIN machine_state_events e
  USING (run_id, machine_id, source_row)
WHERE s.input_tokens <> '' OR s.output_tokens <> '{}'
ORDER BY e.event_id;
COMMIT;
ANALYZE;
SELECT 'simulation_runs' AS table_name, count(*) AS row_count FROM simulation_runs
UNION ALL SELECT 'machines', count(*) FROM machines
UNION ALL SELECT 'machine_state_events', count(*) FROM machine_state_events
UNION ALL SELECT 'buffer_transitions', count(*) FROM buffer_transitions;
