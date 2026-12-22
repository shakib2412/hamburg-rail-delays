-- Q3. The ten weekday-hour slots with the lowest punctuality (enough stops only)
SELECT
    weekday_short,
    lpad(planned_hour::VARCHAR, 2, '0') || ':00' AS hour_label,
    punctuality_stops,
    round(punctuality_rate, 4) AS punctuality_rate,
    round(avg_arrival_delay_min, 2) AS avg_arrival_delay_min
FROM mart_weekday_hour
WHERE punctuality_stops >= getvariable('min_stops_for_ranking')
ORDER BY punctuality_rate
LIMIT 10;
