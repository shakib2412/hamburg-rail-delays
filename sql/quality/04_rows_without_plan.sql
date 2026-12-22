-- Warning: source rows with no planned arrival or departure time. They also have no train
-- type and no delay, so they are dropped from the fact table.
SELECT
    count(*) AS failing_rows,
    'source rows without any planned time (dropped)' AS details
FROM stg_train_stop
WHERE planned_time IS NULL;
