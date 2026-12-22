-- Warning: a train cannot leave a station before it arrives.
SELECT
    count(*) AS failing_rows,
    'stops where planned or actual departure is before arrival' AS details
FROM fact_train_stop
WHERE departure_planned_time < arrival_planned_time
   OR departure_actual_time < arrival_actual_time;
