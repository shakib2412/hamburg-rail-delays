-- Performance per line and month, counted over the line's stops at Hamburg stations.
CREATE OR REPLACE TABLE mart_line_performance AS
SELECT
    f.line_id,
    l.train_category,
    d.year_month,
    count(*) AS planned_stops,
    count_if(f.is_cancelled)::BIGINT AS cancelled_stops,
    count_if(f.in_punctuality_base)::BIGINT AS punctuality_stops,
    count_if(f.in_punctuality_base AND f.is_on_time)::BIGINT AS on_time_stops,
    count_if(f.in_punctuality_base AND f.arrival_delay_min >= 15)::BIGINT AS delayed_15_stops,
    coalesce(sum(f.arrival_delay_min) FILTER (WHERE f.in_punctuality_base), 0)::BIGINT
        AS sum_arrival_delay_min,
    on_time_stops / nullif(punctuality_stops, 0) AS punctuality_rate,
    cancelled_stops / nullif(planned_stops, 0) AS cancellation_rate,
    sum_arrival_delay_min / nullif(punctuality_stops, 0) AS avg_arrival_delay_min
FROM fact_train_stop AS f
INNER JOIN dim_line AS l USING (line_id)
INNER JOIN dim_date AS d USING (service_date)
WHERE f.in_cancellation_base
GROUP BY f.line_id, l.train_category, d.year_month
ORDER BY f.line_id, d.year_month;
