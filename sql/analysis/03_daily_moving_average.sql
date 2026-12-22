-- Q1. Seven-day moving punctuality, computed from rolling sums (not an average of rates)
WITH rolling AS (
    SELECT
        service_date,
        punctuality_rate,
        sum(on_time_stops) OVER w / sum(punctuality_stops) OVER w AS punctuality_7d,
        count(*) OVER w AS days_in_window
    FROM mart_daily_performance
    WINDOW w AS (ORDER BY service_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
),
complete AS (
    -- The first six days of the period have incomplete windows and are not ranked.
    SELECT * FROM rolling WHERE days_in_window = 7
)
SELECT
    rank() OVER (ORDER BY punctuality_7d) AS worst_7d_rank,
    service_date AS window_end_date,
    round(punctuality_7d, 4) AS punctuality_7d,
    round(punctuality_rate, 4) AS punctuality_that_day
FROM complete
ORDER BY worst_7d_rank
LIMIT 10;
