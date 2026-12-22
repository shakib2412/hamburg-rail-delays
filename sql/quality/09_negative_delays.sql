-- Warning: trains arriving much earlier than planned are unusual.
SELECT
    count(*) AS failing_rows,
    'arrivals more than ' || abs(getvariable('negative_delay_min')) || ' min early (min '
        || coalesce(min(arrival_delay_min)::VARCHAR, '-') || ' min)' AS details
FROM fact_train_stop
WHERE in_punctuality_base
  AND arrival_delay_min < getvariable('negative_delay_min');
