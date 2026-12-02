DROP TABLE IF EXISTS buffer_transitions, machine_state_events,
    machines, simulation_runs CASCADE;

-- ER entity: Simulation Run
CREATE TABLE simulation_runs (
    run_id varchar(64) PRIMARY KEY CHECK (btrim(run_id) <> ''),
    configuration_name varchar(128) NOT NULL CHECK (btrim(configuration_name) <> ''),
    total_duration double precision NOT NULL
        CHECK (total_duration > 0 AND total_duration < 'Infinity'::double precision),
    loaded_at timestamp NOT NULL DEFAULT LOCALTIMESTAMP
);

-- ER entity: Machine
CREATE TABLE machines (
    machine_id varchar(32) PRIMARY KEY CHECK (btrim(machine_id) <> ''),
    stage_number smallint NOT NULL CHECK (stage_number IN (1, 2)),
    machine_type char(1) NOT NULL
        CHECK (machine_type IN ('A', 'B', 'C', 'D', 'E', 'F', 'G'))
);

-- ER entity: Machine State Event
-- Relationship "generates" (Run 1:N Event) and "executes" (Machine 1:N Event)
-- tL/tN are logical simulation time, not calendar time.
-- NULL means "not applicable": step_code and processing_time only for busy_N,
-- transport_time only for transporting.
CREATE TABLE machine_state_events (
    event_id bigserial PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    machine_id varchar(32) NOT NULL REFERENCES machines(machine_id) ON DELETE RESTRICT,
    source_row integer NOT NULL CHECK (source_row > 0),
    timestamp_start double precision NOT NULL
        CHECK (timestamp_start >= 0 AND timestamp_start < 'Infinity'::double precision),
    timestamp_end double precision NOT NULL
        CHECK (timestamp_end >= timestamp_start AND timestamp_end < 'Infinity'::double precision),
    phase varchar(32) NOT NULL CHECK (phase IN (
        'idle', 'loading', 'busy_1', 'busy_2', 'busy_3',
        'busy_4', 'busy_5', 'busy_6', 'unloading', 'transporting', 'setup')),
    duration double precision NOT NULL
        CHECK (duration >= 0 AND duration < 'Infinity'::double precision),
    step_code smallint CHECK (step_code BETWEEN 1 AND 6),
    processing_time double precision
        CHECK (processing_time >= 0 AND processing_time < 'Infinity'::double precision),
    transport_time double precision
        CHECK (transport_time >= 0 AND transport_time < 'Infinity'::double precision),
    UNIQUE (run_id, machine_id, source_row),
    UNIQUE (run_id, machine_id, timestamp_start, phase),
    CHECK (abs(duration - (timestamp_end - timestamp_start)) < 0.000001),
    CHECK ((phase ~ '^busy_[1-6]$'
               AND step_code = substring(phase FROM 6)::smallint
               AND processing_time IS NOT NULL)
        OR (phase !~ '^busy_' AND step_code IS NULL AND processing_time IS NULL)),
    CHECK ((phase = 'transporting') = (transport_time IS NOT NULL))
);

-- ER entity: Buffer Snapshot
-- Relationship "has snapshot" (Event 1:0..1 Buffer): UNIQUE NOT NULL FK
CREATE TABLE buffer_transitions (
    buffer_id bigserial PRIMARY KEY,
    event_id bigint NOT NULL UNIQUE
        REFERENCES machine_state_events(event_id) ON DELETE CASCADE,
    input_tokens text[] NOT NULL DEFAULT '{}',
    output_tokens jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(output_tokens) = 'object'),
    CHECK (cardinality(input_tokens) > 0 OR output_tokens <> '{}'::jsonb)
);

CREATE INDEX idx_events_run_machine ON machine_state_events(run_id, machine_id);
CREATE INDEX idx_events_phase ON machine_state_events(phase);
