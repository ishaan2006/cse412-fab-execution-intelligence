\set ON_ERROR_STOP on
\echo 'rebuild schema'
\i sql/01_schema.sql
\echo 'load 18 runs'
\i sql/02_load.sql
