-- Q3. Punctuality by time band and train category (join of fact, dim_hour and dim_date)
SELECT
    f.train_category,
    h.time_band,
    count_if(f.in_punctuality_base) AS punctuality_stops,
    round(count_if(f.in_punctuality_base AND f.is_on_time) / count_if(f.in_punctuality_base), 4)
        AS punctuality_rate,
    round(count_if(f.is_cancelled) / count(*), 4) AS cancellation_rate
FROM fact_train_stop AS f
INNER JOIN dim_hour AS h ON h.hour_of_day = f.planned_hour
INNER JOIN dim_date AS d USING (service_date)
WHERE f.in_cancellation_base
  AND d.day_type = 'Weekday'
GROUP BY f.train_category, h.time_band
ORDER BY f.train_category, punctuality_rate;
