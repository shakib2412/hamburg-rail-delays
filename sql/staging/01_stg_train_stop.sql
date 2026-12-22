-- Staging: all ingested Hamburg rows, unchanged, plus the month file they came from.
-- One row per source row. Duplicates and rows without a planned time are still here;
-- they are handled in fact_train_stop and counted by the quality checks.
CREATE OR REPLACE TABLE stg_train_stop AS
SELECT
    src.*,
    regexp_extract(src.filename, 'stops_(\d{4}-\d{2})\.parquet', 1) AS source_month,
    coalesce(src.arrival_planned_time, src.departure_planned_time) AS planned_time
FROM read_parquet(getvariable('stops_glob'), filename = true) AS src;
