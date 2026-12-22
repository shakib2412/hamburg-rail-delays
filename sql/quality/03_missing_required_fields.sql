-- Error: fields every fact row needs.
SELECT
    count(*) AS failing_rows,
    'fact rows with null stop_id, station_id, service_date, planned_hour or train_type'
        AS details
FROM fact_train_stop
WHERE stop_id IS NULL
   OR station_id IS NULL
   OR service_date IS NULL
   OR planned_hour IS NULL
   OR train_type IS NULL;
