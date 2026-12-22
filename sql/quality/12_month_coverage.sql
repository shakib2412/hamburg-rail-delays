-- Error: every configured month must have been ingested.
SELECT
    count(*) AS failing_rows,
    coalesce(
        'months not ingested: ' || string_agg(m, ', ' ORDER BY m),
        'all configured months are ingested'
    ) AS details
FROM (SELECT unnest(getvariable('expected_months')) AS m)
WHERE m NOT IN (SELECT DISTINCT source_month FROM stg_train_stop);
