-- Error: every mart must add up to the same totals as the fact table.
WITH fact AS (
    SELECT
        count(*) AS planned,
        count_if(is_cancelled) AS cancelled,
        count_if(in_punctuality_base) AS punct,
        count_if(in_punctuality_base AND is_on_time) AS on_time
    FROM fact_train_stop
    WHERE in_cancellation_base
),
marts AS (
    SELECT 'mart_daily_performance' AS mart, sum(planned_stops) AS planned,
        sum(cancelled_stops) AS cancelled, sum(punctuality_stops) AS punct,
        sum(on_time_stops) AS on_time
    FROM mart_daily_performance
    UNION ALL
    SELECT 'mart_station_performance', sum(planned_stops), sum(cancelled_stops),
        sum(punctuality_stops), sum(on_time_stops)
    FROM mart_station_performance
    UNION ALL
    SELECT 'mart_line_performance', sum(planned_stops), sum(cancelled_stops),
        sum(punctuality_stops), sum(on_time_stops)
    FROM mart_line_performance
    UNION ALL
    SELECT 'mart_weekday_hour', sum(planned_stops), sum(cancelled_stops),
        sum(punctuality_stops), sum(on_time_stops)
    FROM mart_weekday_hour
    UNION ALL
    SELECT 'agg_station_hour_daily', sum(planned_stops), sum(cancelled_stops),
        sum(punctuality_stops), sum(on_time_stops)
    FROM agg_station_hour_daily
    UNION ALL
    SELECT 'agg_line_station_daily', sum(planned_stops), sum(cancelled_stops),
        sum(punctuality_stops), sum(on_time_stops)
    FROM agg_line_station_daily
)
SELECT
    count(*) AS failing_rows,
    coalesce(
        'marts not matching fact totals: ' || string_agg(m.mart, ', '),
        'all marts match the fact table'
    ) AS details
FROM marts AS m, fact AS f
WHERE m.planned IS DISTINCT FROM f.planned
   OR m.cancelled IS DISTINCT FROM f.cancelled
   OR m.punct IS DISTINCT FROM f.punct
   OR m.on_time IS DISTINCT FROM f.on_time;
