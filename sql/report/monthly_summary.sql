-- One row per month for the automated monthly report (Google Apps Script).
-- Worst station and line only consider groups with enough stops to be ranked.
WITH monthly AS (
    SELECT
        year_month,
        sum(planned_stops)::BIGINT AS planned_stops,
        sum(cancelled_stops)::BIGINT AS cancelled_stops,
        sum(punctuality_stops)::BIGINT AS punctuality_stops,
        sum(on_time_stops)::BIGINT AS on_time_stops,
        sum(sum_arrival_delay_min)::BIGINT AS sum_arrival_delay_min
    FROM mart_daily_performance
    GROUP BY year_month
),
worst_station AS (
    SELECT year_month, station_name, punctuality_rate
    FROM mart_station_performance
    WHERE punctuality_stops >= getvariable('min_stops_for_ranking')
    QUALIFY row_number() OVER (PARTITION BY year_month ORDER BY punctuality_rate, station_name) = 1
),
worst_line AS (
    SELECT year_month, line_id, punctuality_rate
    FROM mart_line_performance
    WHERE punctuality_stops >= getvariable('min_stops_for_ranking')
    QUALIFY row_number() OVER (PARTITION BY year_month ORDER BY punctuality_rate, line_id) = 1
),
missing AS (
    SELECT year_month, count(*) AS detected_missing_hours
    FROM quality_missing_hours
    GROUP BY year_month
)
SELECT
    m.year_month AS month,
    m.planned_stops,
    m.cancelled_stops,
    round(m.cancelled_stops / nullif(m.planned_stops, 0), 4) AS cancellation_rate,
    m.punctuality_stops,
    m.on_time_stops,
    round(m.on_time_stops / nullif(m.punctuality_stops, 0), 4) AS punctuality_rate,
    round(m.sum_arrival_delay_min / nullif(m.punctuality_stops, 0), 2) AS avg_arrival_delay_min,
    ws.station_name AS worst_station,
    round(ws.punctuality_rate, 4) AS worst_station_punctuality_rate,
    wl.line_id AS worst_line,
    round(wl.punctuality_rate, 4) AS worst_line_punctuality_rate,
    coalesce(mi.detected_missing_hours, 0)::INTEGER AS detected_missing_hours,
    sm.missing_hours AS source_reported_missing_hours
FROM monthly AS m
LEFT JOIN worst_station AS ws USING (year_month)
LEFT JOIN worst_line AS wl USING (year_month)
LEFT JOIN missing AS mi USING (year_month)
LEFT JOIN seed_source_missing_hours AS sm USING (year_month)
ORDER BY m.year_month;
