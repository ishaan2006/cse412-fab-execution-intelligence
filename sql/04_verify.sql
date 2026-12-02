\set ON_ERROR_STOP on
\echo '=== Integrity assertions ==='
DO $$
BEGIN
    IF (SELECT count(*) FROM simulation_runs) <> 18
       OR (SELECT count(*) FROM machines) <> 12
       OR (SELECT count(*) FROM machine_state_events) <> 11826
       OR NOT EXISTS (SELECT 1 FROM buffer_transitions) THEN
        RAISE EXCEPTION 'Unexpected population counts';
    END IF;
    IF EXISTS (
        SELECT 1 FROM machine_state_events e JOIN simulation_runs r USING (run_id)
        GROUP BY e.run_id, e.machine_id, r.total_duration
        HAVING abs(sum(e.duration) - r.total_duration) > 0.000001
            OR sum(CASE WHEN phase LIKE 'busy\_%' THEN e.duration ELSE 0 END)
               > r.total_duration + 0.000001
    ) THEN RAISE EXCEPTION 'Invalid machine timeline or utilization'; END IF;
    IF EXISTS (
        SELECT 1 FROM (
            SELECT timestamp_start,
                lag(timestamp_end) OVER (
                    PARTITION BY run_id, machine_id
                    ORDER BY timestamp_start, source_row
                ) AS previous_end
            FROM machine_state_events
        ) t WHERE abs(timestamp_start - previous_end) > 0.000001
    ) THEN RAISE EXCEPTION 'Overlapping or discontinuous machine timeline'; END IF;
    IF EXISTS (SELECT 1 FROM simulation_runs WHERE run_id = '12-18-6-1541-c1-w5000') THEN
        RAISE EXCEPTION 'Demo did not clean up';
    END IF;
END $$;
-- NULL appears only where an attribute does not apply to the phase.
-- Required attributes are NOT NULL in the DDL; this shows the actual counts.
\echo 'BEGIN_OUTPUT_NULLS'
SELECT 'simulation_runs' AS table_name, count(*) AS rows_with_null,
       0::bigint AS null_where_value_applies
FROM simulation_runs t WHERE to_jsonb(t) @? '$.* ? (@ == null)'
UNION ALL SELECT 'machines', count(*), 0 FROM machines t
WHERE to_jsonb(t) @? '$.* ? (@ == null)'
UNION ALL SELECT 'machine_state_events',
       count(*) FILTER (WHERE to_jsonb(t) @? '$.* ? (@ == null)'),
       count(*) FILTER (WHERE (phase LIKE 'busy\_%' AND (step_code IS NULL OR processing_time IS NULL))
                           OR (phase = 'transporting' AND transport_time IS NULL))
FROM machine_state_events t
UNION ALL SELECT 'buffer_transitions', count(*), 0 FROM buffer_transitions t
WHERE to_jsonb(t) @? '$.* ? (@ == null)';
\echo 'END_OUTPUT_NULLS'
-- Deliberately invalid writes must fail inside isolated exception blocks.
DO $$
DECLARE
    test_event_id bigint;
BEGIN
    BEGIN
        INSERT INTO machines VALUES ('INVALID', 3, 'C');
        RAISE EXCEPTION 'Stage CHECK accepted bad value';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO machine_state_events(
            run_id, machine_id, source_row, timestamp_start, timestamp_end,
            phase, duration, step_code, processing_time, transport_time)
        VALUES ('0-18-0-664', 'a1', 999999, 0, 1, 'idle', 1, 3, 10, NULL);
        RAISE EXCEPTION 'Step CHECK accepted a step on an idle interval';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO buffer_transitions(event_id, input_tokens) VALUES (-1, ARRAY['X']);
        RAISE EXCEPTION 'FK accepted orphan';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    BEGIN
        INSERT INTO buffer_transitions(event_id, input_tokens)
        SELECT event_id, ARRAY['X'] FROM buffer_transitions LIMIT 1;
        RAISE EXCEPTION '1:1 UNIQUE accepted duplicate';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
        DELETE FROM machines WHERE machine_id = 'a1';
        RAISE EXCEPTION 'RESTRICT allowed deletion of a used machine';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    INSERT INTO simulation_runs(run_id, configuration_name, total_duration)
    VALUES ('VERIFY_CASCADE', 'Temporary integrity check', 1);
    INSERT INTO machine_state_events(
        run_id, machine_id, source_row, timestamp_start, timestamp_end,
        phase, duration, step_code, processing_time, transport_time)
    VALUES ('VERIFY_CASCADE', 'a1', 1, 0, 1, 'idle', 1, NULL, NULL, NULL)
    RETURNING event_id INTO test_event_id;
    INSERT INTO buffer_transitions(event_id, input_tokens)
    VALUES (test_event_id, ARRAY['TEST']);
    DELETE FROM simulation_runs WHERE run_id = 'VERIFY_CASCADE';
    IF EXISTS (SELECT 1 FROM machine_state_events WHERE event_id = test_event_id)
       OR EXISTS (SELECT 1 FROM buffer_transitions WHERE event_id = test_event_id) THEN
        RAISE EXCEPTION 'Run-event-buffer cascade did not remove descendants';
    END IF;
END $$;
\echo 'All integrity checks passed.'
