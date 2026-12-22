-- Q1. Overall punctuality, cancellations and average arrival delay for the whole period
SELECT
    min(service_date) AS first_day,
    max(service_date) AS last_day,
    sum(planned_stops)::BIGINT AS planned_stops,
    sum(cancelled_stops)::BIGINT AS cancelled_stops,
    round(sum(cancelled_stops) / sum(planned_stops), 4) AS cancellation_rate,
    sum(punctuality_stops)::BIGINT AS punctuality_stops,
    sum(on_time_stops)::BIGINT AS on_time_stops,
    round(sum(on_time_stops) / sum(punctuality_stops), 4) AS punctuality_rate,
    round(sum(delayed_15_stops) / sum(punctuality_stops), 4) AS share_15_min_late,
    round(sum(sum_arrival_delay_min) / sum(punctuality_stops), 2) AS avg_arrival_delay_min
FROM mart_daily_performance;
