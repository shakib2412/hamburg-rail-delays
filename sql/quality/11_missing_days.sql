-- Error: a day of the period with no rail stops at all means a month was not ingested
-- correctly.
SELECT
    count(*) AS failing_rows,
    coalesce(
        'days without stops: ' || string_agg(service_date::VARCHAR, ', ' ORDER BY service_date),
        'every day has stops'
    ) AS details
FROM mart_daily_performance
WHERE planned_stops = 0;
