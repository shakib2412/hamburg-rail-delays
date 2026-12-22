-- Q2. Line ranking by punctuality at Hamburg stations, within each train category
WITH line AS (
    SELECT
        line_id,
        train_category,
        sum(punctuality_stops)::BIGINT AS punctuality_stops,
        sum(on_time_stops) / sum(punctuality_stops) AS punctuality_rate,
        sum(cancelled_stops) / sum(planned_stops) AS cancellation_rate
    FROM mart_line_performance
    GROUP BY line_id, train_category
    HAVING sum(punctuality_stops) >= getvariable('min_stops_for_ranking')
)
SELECT
    train_category,
    rank() OVER (PARTITION BY train_category ORDER BY punctuality_rate) AS worst_rank_in_category,
    line_id,
    punctuality_stops,
    round(punctuality_rate, 4) AS punctuality_rate,
    round(cancellation_rate, 4) AS cancellation_rate
FROM line
ORDER BY train_category, worst_rank_in_category;
