-- Staging: every station in the source whose name looks like Hamburg, per month.
-- Used by the unknown-station check to spot stations that are not in config/stations.csv.
CREATE OR REPLACE TABLE stg_station_candidate AS
SELECT
    regexp_extract(src.filename, 'candidates_(\d{4}-\d{2})\.parquet', 1) AS source_month,
    src.eva,
    src.station_name,
    src.xml_station_name,
    src.n_rows
FROM read_parquet(getvariable('candidates_glob'), filename = true) AS src;
