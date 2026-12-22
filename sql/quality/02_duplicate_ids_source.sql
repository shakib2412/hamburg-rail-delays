-- Warning: duplicate ids in the source were resolved by the dedup rule in fact_train_stop.
SELECT
    count(*) - count(DISTINCT id) AS failing_rows,
    'source rows sharing an id with another row (resolved: one kept per id)' AS details
FROM stg_train_stop
WHERE planned_time IS NOT NULL;
