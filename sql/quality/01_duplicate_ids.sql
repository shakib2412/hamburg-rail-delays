-- Error: the fact table must have one row per stop id.
SELECT
    count(*) - count(DISTINCT stop_id) AS failing_rows,
    'duplicate stop_id values in fact_train_stop' AS details
FROM fact_train_stop;
