-- Q1. Monthly trend with month-over-month change (LAG window function)
WITH monthly AS (
    SELECT
        year_month,
        sum(planned_stops)::BIGINT AS planned_stops,
        sum(on_time_stops) / sum(punctuality_stops) AS punctuality_rate,
        sum(cancelled_stops) / sum(planned_stops) AS cancellation_rate
    FROM mart_daily_performance
    GROUP BY year_month
)
SELECT
    year_month,
    planned_stops,
    round(punctuality_rate, 4) AS punctuality_rate,
    round(100 * (punctuality_rate - lag(punctuality_rate) OVER (ORDER BY year_month)), 2)
        AS punctuality_change_pp,
    round(cancellation_rate, 4) AS cancellation_rate,
    round(100 * (cancellation_rate - lag(cancellation_rate) OVER (ORDER BY year_month)), 2)
        AS cancellation_change_pp
FROM monthly
ORDER BY year_month;
