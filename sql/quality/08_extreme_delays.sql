-- Warning: very large arrival delays. They can be real, but deserve a look.
SELECT
    count(*) AS failing_rows,
    'arrivals more than ' || getvariable('extreme_delay_min') || ' min late (max '
        || coalesce(max(arrival_delay_min)::VARCHAR, '-') || ' min)' AS details
FROM fact_train_stop
WHERE in_punctuality_base
  AND arrival_delay_min > getvariable('extreme_delay_min');
