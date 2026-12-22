-- Daily performance for all Hamburg stations. Every day of the period has a row, so a day
-- without data shows up as zero stops instead of silently disappearing.
CREATE OR REPLACE TABLE mart_daily_performance AS
WITH daily AS (
    SELECT
        service_date,
        count(*) AS planned_stops,
        count_if(is_cancelled)::BIGINT AS cancelled_stops,
        count_if(in_punctuality_base)::BIGINT AS punctuality_stops,
        count_if(in_punctuality_base AND is_on_time)::BIGINT AS on_time_stops,
        count_if(in_punctuality_base AND arrival_delay_min >= 15)::BIGINT AS delayed_15_stops,
        coalesce(sum(arrival_delay_min) FILTER (WHERE in_punctuality_base), 0)::BIGINT AS sum_arrival_delay_min
    FROM fact_train_stop
    WHERE in_cancellation_base
    GROUP BY service_date
)
SELECT
    d.service_date,
    d.year_month,
    d.iso_weekday,
    d.day_type,
    coalesce(x.planned_stops, 0) AS planned_stops,
    coalesce(x.cancelled_stops, 0) AS cancelled_stops,
    coalesce(x.punctuality_stops, 0) AS punctuality_stops,
    coalesce(x.on_time_stops, 0) AS on_time_stops,
    coalesce(x.delayed_15_stops, 0) AS delayed_15_stops,
    coalesce(x.sum_arrival_delay_min, 0) AS sum_arrival_delay_min,
    x.on_time_stops / nullif(x.punctuality_stops, 0) AS punctuality_rate,
    x.cancelled_stops / nullif(x.planned_stops, 0) AS cancellation_rate,
    x.sum_arrival_delay_min / nullif(x.punctuality_stops, 0) AS avg_arrival_delay_min
FROM dim_date AS d
LEFT JOIN daily AS x USING (service_date)
ORDER BY d.service_date;
