\set ON_ERROR_STOP on
\pset pager off
\pset null '(NULL)'
\echo 'tables'
\dt
\echo 'runs'
\d simulation_runs
\echo 'events and run/machine relationships'
\d machine_state_events
\echo 'machines'
\d machines
\echo 'buffers and event relationship'
\d buffer_transitions
\echo 'all 18 runs'
\echo 'BEGIN_OUTPUT_SAMPLE_RUNS'
SELECT * FROM simulation_runs ORDER BY run_id;
\echo 'END_OUTPUT_SAMPLE_RUNS'
\echo 'all 12 machines'
\echo 'BEGIN_OUTPUT_SAMPLE_MACHINES'
SELECT * FROM machines ORDER BY machine_id;
\echo 'END_OUTPUT_SAMPLE_MACHINES'
\echo 'first 10 state events'
\echo 'BEGIN_OUTPUT_SAMPLE_EVENTS'
SELECT * FROM machine_state_events ORDER BY event_id LIMIT 10;
\echo 'END_OUTPUT_SAMPLE_EVENTS'
\echo 'first 10 buffer transitions'
\echo 'BEGIN_OUTPUT_SAMPLE_BUFFERS'
SELECT * FROM buffer_transitions ORDER BY buffer_id LIMIT 10;
\echo 'END_OUTPUT_SAMPLE_BUFFERS'
\echo 'insert, update, delete, and proposal queries'
\i sql/03_queries.sql
