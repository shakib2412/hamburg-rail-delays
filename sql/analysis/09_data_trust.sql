-- Q5. How much to trust the data: detected vs. source-reported missing hours per month
WITH detected AS (
    SELECT year_month, count(*) AS detected_missing_hours
    FROM quality_missing_hours
    GROUP BY year_month
)
SELECT
    d.year_month,
    sum(d.planned_stops)::BIGINT AS planned_stops,
    coalesce(any_value(x.detected_missing_hours), 0) AS detected_missing_hours,
    any_value(s.missing_hours) AS source_reported_missing_hours
FROM mart_daily_performance AS d
LEFT JOIN detected AS x USING (year_month)
LEFT JOIN seed_source_missing_hours AS s USING (year_month)
GROUP BY d.year_month
ORDER BY d.year_month;
