-- Warning: train types not listed in config/train_types.csv (they count as rail, "Other").
SELECT
    count(*) AS failing_rows,
    coalesce(
        'unknown types: ' || string_agg(DISTINCT train_type, ', '),
        'all train types are known'
    ) AS details
FROM fact_train_stop
WHERE train_category = 'Other';
